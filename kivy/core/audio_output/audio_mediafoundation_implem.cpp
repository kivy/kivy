/*
 * Audio provider implementation for Windows using Media Foundation.
 * See audio_mediafoundation_implem.h for the summary and why this is a
 * separate translation unit.
 *
 * Every method runs on Kivy's thread except EngineNotify::EventNotify,
 * which Media Foundation calls on its own threads. It only sets atomics
 * and a Win32 event, under a lock that shutdown() also takes, so no event
 * is handled after shutdown() returns.
 */

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX

#include <windows.h>
#include <mfapi.h>
#include <mfidl.h>
#include <mfmediaengine.h>
#include <mferror.h>
#include <nserror.h>

#include <atomic>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <string>
#include <vector>

#include "audio_mediafoundation_implem.h"

static std::wstring utf8_to_wide(const char *s) {
    if (!s || !*s) return std::wstring();
    int len = MultiByteToWideChar(CP_UTF8, 0, s, -1, nullptr, 0);
    std::vector<wchar_t> buf(len);
    MultiByteToWideChar(CP_UTF8, 0, s, -1, buf.data(), len);
    return std::wstring(buf.data());
}

// A local path (no "://") becomes the file:/// URI IMFMediaEngine::SetSource
// expects; a URL is passed through.
static std::wstring to_source_uri(const std::wstring &url) {
    if (url.find(L"://") != std::wstring::npos) return url;
    wchar_t fullPath[MAX_PATH];
    if (!GetFullPathNameW(url.c_str(), MAX_PATH, fullPath, nullptr)) return url;
    std::wstring uri = L"file:///";
    for (wchar_t *p = fullPath; *p; p++) uri += (*p == L'\\') ? L'/' : *p;
    return uri;
}

// ---------------------------------------------------------------------
// COM/MF runtime, reference-counted over the players in this module, as
// in the video provider. MFStartup/MFShutdown and CoInitializeEx/
// CoUninitialize are themselves counted per process, so this module and
// the video provider each balance only their own calls.
//
// Kivy's thread is already a single-threaded apartment once SDL3 has
// created the window; then CoInitializeEx returns S_FALSE and only bumps
// COM's count. A sound loaded before the window exists initializes COM
// here. CoUninitialize balances only a CoInitializeEx that succeeded.
// ---------------------------------------------------------------------
static int g_mf_runtime_refcount = 0;
static bool g_com_initialized_by_us = false;

static void mf_runtime_acquire() {
    if (g_mf_runtime_refcount++ == 0) {
        HRESULT hr = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
        g_com_initialized_by_us = SUCCEEDED(hr);
        MFStartup(MF_VERSION);
    }
}

static void mf_runtime_release() {
    if (--g_mf_runtime_refcount == 0) {
        MFShutdown();
        if (g_com_initialized_by_us) {
            CoUninitialize();
            g_com_initialized_by_us = false;
        }
    }
}

// ---------------------------------------------------------------------
// IMFMediaEngineNotify. Runs on Media Foundation threads: atomics and a
// Win32 event only, never Python.
// ---------------------------------------------------------------------
class EngineNotify : public IMFMediaEngineNotify {
public:
    std::atomic<ULONG> ref{1};
    std::atomic<bool> loaded{false};
    std::atomic<bool> ended{false};
    // MF_MEDIA_ENGINE_EVENT_ERROR: errCode and errHr are written before
    // `errored` is set, so a reader that sees `errored` sees both.
    std::atomic<DWORD> errCode{0};
    std::atomic<HRESULT> errHr{S_OK};
    std::atomic<bool> errored{false};
    // Set on LOADEDMETADATA, ERROR, and by close().
    HANDLE ready;
    CRITICAL_SECTION lock;
    bool closed = false;

    EngineNotify() {
        ready = CreateEventW(nullptr, TRUE, FALSE, nullptr);
        InitializeCriticalSection(&lock);
    }
    virtual ~EngineNotify() {
        if (ready) CloseHandle(ready);
        DeleteCriticalSection(&lock);
    }

    // After close() returns, EventNotify changes nothing.
    void close() {
        EnterCriticalSection(&lock);
        closed = true;
        if (ready) SetEvent(ready);
        LeaveCriticalSection(&lock);
    }

    STDMETHODIMP QueryInterface(REFIID riid, void **ppv) override {
        if (riid == __uuidof(IMFMediaEngineNotify) || riid == IID_IUnknown) {
            *ppv = static_cast<IMFMediaEngineNotify*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    STDMETHODIMP_(ULONG) AddRef() override { return ++ref; }
    STDMETHODIMP_(ULONG) Release() override {
        ULONG r = --ref;
        if (r == 0) delete this;
        return r;
    }
    STDMETHODIMP EventNotify(DWORD event, DWORD_PTR param1, DWORD param2) override {
        EnterCriticalSection(&lock);
        if (!closed) {
            switch (event) {
                case MF_MEDIA_ENGINE_EVENT_LOADEDMETADATA:
                    loaded = true;
                    SetEvent(ready);
                    break;
                case MF_MEDIA_ENGINE_EVENT_ENDED:
                    ended = true;
                    break;
                case MF_MEDIA_ENGINE_EVENT_ERROR:
                    errCode = (DWORD)param1;
                    errHr = (HRESULT)param2;
                    errored = true;
                    SetEvent(ready);
                    break;
            }
        }
        LeaveCriticalSection(&lock);
        return S_OK;
    }
};

// ---------------------------------------------------------------------
// Source creation through the system source resolver, as in the video
// provider (video_mediafoundation_implem.cpp has the full explanation):
// without it IMFMediaEngine only opens what an HTML5 <audio> element
// would, even when Windows has a source and decoder for the file.
// ---------------------------------------------------------------------

// Completes one resolver request by invoking the engine's callback with
// the media source (or the resolver's failure) as the result object.
class ResolveCallback : public IMFAsyncCallback {
public:
    std::atomic<ULONG> ref{1};
    IMFSourceResolver *resolver;
    bool fromByteStream;
    IMFAsyncCallback *engineCb;
    IUnknown *engineState;

    ResolveCallback(IMFSourceResolver *r, bool bs, IMFAsyncCallback *cb, IUnknown *st)
        : resolver(r), fromByteStream(bs), engineCb(cb), engineState(st) {
        resolver->AddRef();
        engineCb->AddRef();
        if (engineState) engineState->AddRef();
    }
    virtual ~ResolveCallback() {
        resolver->Release();
        engineCb->Release();
        if (engineState) engineState->Release();
    }

    STDMETHODIMP QueryInterface(REFIID riid, void **ppv) override {
        if (riid == __uuidof(IMFAsyncCallback) || riid == IID_IUnknown) {
            *ppv = static_cast<IMFAsyncCallback*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    STDMETHODIMP_(ULONG) AddRef() override { return ++ref; }
    STDMETHODIMP_(ULONG) Release() override {
        ULONG r = --ref;
        if (r == 0) delete this;
        return r;
    }
    STDMETHODIMP GetParameters(DWORD *, DWORD *) override { return E_NOTIMPL; }
    STDMETHODIMP Invoke(IMFAsyncResult *result) override {
        MF_OBJECT_TYPE type = MF_OBJECT_INVALID;
        IUnknown *source = nullptr;
        HRESULT hr = fromByteStream
            ? resolver->EndCreateObjectFromByteStream(result, &type, &source)
            : resolver->EndCreateObjectFromURL(result, &type, &source);
        IMFAsyncResult *out = nullptr;
        if (SUCCEEDED(MFCreateAsyncResult(source, engineCb, engineState, &out))) {
            out->SetStatus(hr);
            MFInvokeCallback(out);
            out->Release();
        }
        if (source) source->Release();
        Release();  // the reference taken for this request
        return S_OK;
    }
};

class SourceExtension : public IMFMediaEngineExtension {
public:
    std::atomic<ULONG> ref{1};

    STDMETHODIMP QueryInterface(REFIID riid, void **ppv) override {
        if (riid == __uuidof(IMFMediaEngineExtension) || riid == IID_IUnknown) {
            *ppv = static_cast<IMFMediaEngineExtension*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    STDMETHODIMP_(ULONG) AddRef() override { return ++ref; }
    STDMETHODIMP_(ULONG) Release() override {
        ULONG r = --ref;
        if (r == 0) delete this;
        return r;
    }

    STDMETHODIMP CanPlayType(BOOL, BSTR, MF_MEDIA_ENGINE_CANPLAY *answer) override {
        // Only resolving the actual file can tell.
        *answer = MF_MEDIA_ENGINE_CANPLAY_MAYBE;
        return S_OK;
    }

    STDMETHODIMP BeginCreateObject(BSTR url, IMFByteStream *byteStream,
                                   MF_OBJECT_TYPE type, IUnknown **cancelCookie,
                                   IMFAsyncCallback *callback, IUnknown *state) override {
        if (cancelCookie) *cancelCookie = nullptr;
        // Only the media source is ours to create; the engine opens the
        // byte stream itself and passes it back in here.
        if (type != MF_OBJECT_MEDIASOURCE) return MF_E_UNSUPPORTED_BYTESTREAM_TYPE;

        IMFSourceResolver *resolver = nullptr;
        HRESULT hr = MFCreateSourceResolver(&resolver);
        if (FAILED(hr)) return hr;
        const DWORD flags = MF_RESOLUTION_MEDIASOURCE |
            MF_RESOLUTION_CONTENT_DOES_NOT_HAVE_TO_MATCH_EXTENSION_OR_MIME_TYPE;
        ResolveCallback *cb = new ResolveCallback(resolver, byteStream != nullptr,
                                                  callback, state);
        hr = byteStream
            ? resolver->BeginCreateObjectFromByteStream(byteStream, url, flags, nullptr,
                                                        nullptr, cb, nullptr)
            : resolver->BeginCreateObjectFromURL(url, flags, nullptr, nullptr, cb, nullptr);
        resolver->Release();
        // On success cb's own reference is released in Invoke().
        if (FAILED(hr)) cb->Release();
        return hr;
    }

    STDMETHODIMP CancelObjectCreation(IUnknown *) override { return E_NOTIMPL; }

    STDMETHODIMP EndCreateObject(IMFAsyncResult *result, IUnknown **object) override {
        *object = nullptr;
        HRESULT hr = result->GetStatus();
        if (FAILED(hr)) return hr;
        return result->GetObject(object);
    }
};

// ---------------------------------------------------------------------
// Player
// ---------------------------------------------------------------------
struct MFAudioPlayerImpl {
    IMFMediaEngine *engine = nullptr;
    EngineNotify *notify = nullptr;
    bool runtimeHeld = false;
    bool shutDown = false;
    bool started = false;  // play() was called since the source was opened
    int live = -1;  // isLive(): -1 until the metadata is loaded
    char lastErrorBuf[256] = {0};

    explicit MFAudioPlayerImpl(const char *url) {
        mf_runtime_acquire();
        runtimeHeld = true;
        notify = new EngineNotify();
        HRESULT hr = createEngine();
        if (FAILED(hr)) {
            setError("could not create the Media Foundation engine (HRESULT 0x%08lX)",
                     (unsigned long)hr);
            return;
        }
        std::wstring uri = to_source_uri(utf8_to_wide(url));
        BSTR bstr = SysAllocString(uri.c_str());
        hr = engine->SetSource(bstr);
        SysFreeString(bstr);
        if (FAILED(hr)) {
            setError("could not open the source (HRESULT 0x%08lX)", (unsigned long)hr);
        }
    }

    ~MFAudioPlayerImpl() { shutdown(); }

    void setError(const char *fmt, ...) {
        va_list args;
        va_start(args, fmt);
        vsnprintf(lastErrorBuf, sizeof(lastErrorBuf), fmt, args);
        va_end(args);
    }

    HRESULT createEngine() {
        IMFAttributes *attrs = nullptr;
        HRESULT hr = MFCreateAttributes(&attrs, 2);
        if (FAILED(hr)) return hr;
        SourceExtension *ext = new SourceExtension();
        attrs->SetUnknown(MF_MEDIA_ENGINE_CALLBACK, notify);
        attrs->SetUnknown(MF_MEDIA_ENGINE_EXTENSION, ext);
        ext->Release();  // the attribute store holds its own reference

        IMFMediaEngineClassFactory *factory = nullptr;
        hr = CoCreateInstance(CLSID_MFMediaEngineClassFactory, nullptr, CLSCTX_INPROC_SERVER,
                              __uuidof(IMFMediaEngineClassFactory), (void**)&factory);
        if (SUCCEEDED(hr)) {
            hr = factory->CreateInstance(MF_MEDIA_ENGINE_AUDIOONLY, attrs, &engine);
            factory->Release();
        }
        attrs->Release();
        return hr;
    }

    int waitReady(int timeout_ms) {
        if (shutDown || lastErrorBuf[0]) return -1;
        WaitForSingleObject(notify->ready, (DWORD)timeout_ms);
        if (shutDown || notify->errored.load()) return -1;
        return notify->loaded.load() ? 1 : 0;
    }

    bool hasError() {
        if (lastErrorBuf[0]) return true;
        if (!notify || !notify->errored.load()) return false;
        HRESULT hr = notify->errHr.load();
        const char *what = "unknown error";
        switch (notify->errCode.load()) {
            case MF_MEDIA_ENGINE_ERR_ABORTED: what = "aborted"; break;
            case MF_MEDIA_ENGINE_ERR_NETWORK: what = "network error"; break;
            case MF_MEDIA_ENGINE_ERR_DECODE: what = "decode error"; break;
            case MF_MEDIA_ENGINE_ERR_SRC_NOT_SUPPORTED:
                what = "format not supported (no Media Foundation source or "
                       "decoder installed for it)";
                break;
            case MF_MEDIA_ENGINE_ERR_ENCRYPTED: what = "encrypted media"; break;
        }
        if (hr == HRESULT_FROM_WIN32(ERROR_FILE_NOT_FOUND) ||
                hr == HRESULT_FROM_WIN32(ERROR_PATH_NOT_FOUND)) {
            what = "file not found";
        } else if (hr == MF_E_NO_AUDIO_PLAYBACK_DEVICE) {
            what = "no audio output device";
        } else if (hr == NS_E_FILE_NOT_FOUND) {
            what = "not found on the server";
        } else if (hr == NS_E_SERVER_NOT_FOUND) {
            // Also what a refused connection gives, after about 25 s.
            what = "could not reach the server";
        }
        setError("%s (HRESULT 0x%08lX)", what, (unsigned long)hr);
        return true;
    }

    void shutdown() {
        if (shutDown) return;
        shutDown = true;
        if (notify) notify->close();
        if (engine) {
            engine->Shutdown();
            engine->Release();
            engine = nullptr;
        }
        if (notify) {
            notify->Release();
            notify = nullptr;
        }
        if (runtimeHeld) {
            runtimeHeld = false;
            mf_runtime_release();
        }
    }
};

AudioPlayer::AudioPlayer(const char *url) : impl(new MFAudioPlayerImpl(url)) {}
AudioPlayer::~AudioPlayer() { delete impl; }

int AudioPlayer::waitReady(int timeout_ms) { return impl->waitReady(timeout_ms); }

void AudioPlayer::play() {
    if (!impl->engine) return;
    impl->notify->ended = false;
    impl->started = true;
    impl->engine->Play();
}

void AudioPlayer::pause() {
    if (impl->engine) impl->engine->Pause();
}

void AudioPlayer::stop() {
    if (!impl->engine) return;
    impl->engine->Pause();
    impl->engine->SetCurrentTime(0.0);
    impl->notify->ended = false;
}

void AudioPlayer::seek(double seconds) {
    if (impl->engine) impl->engine->SetCurrentTime(seconds);
}

double AudioPlayer::position() {
    if (!impl->engine) return 0.0;
    double t = impl->engine->GetCurrentTime();
    return std::isfinite(t) ? t : 0.0;
}

double AudioPlayer::duration() {
    if (!impl->engine) return 0.0;
    double d = impl->engine->GetDuration();
    return std::isfinite(d) && d > 0.0 ? d : 0.0;
}

bool AudioPlayer::isLive() {
    if (impl->live < 0) {
        if (!impl->engine || !impl->notify->loaded.load()) return false;
        // Decided once: at the end of a live stream, Media Foundation
        // reports how much was received as its duration.
        double d = impl->engine->GetDuration();
        impl->live = std::isfinite(d) && d > 0.0 ? 0 : 1;
    }
    return impl->live == 1;
}

void AudioPlayer::setVolume(double v) {
    if (impl->engine) impl->engine->SetVolume(v);
}

void AudioPlayer::setLoop(bool loop) {
    if (impl->engine) impl->engine->SetLoop(loop ? TRUE : FALSE);
}

void AudioPlayer::setRate(double rate) {
    if (!impl->engine) return;
    if (!impl->started || isLive()) {
        // The default rate is what a later load would reset to; set both.
        impl->engine->SetDefaultPlaybackRate(rate);
        impl->engine->SetPlaybackRate(rate);
        return;
    }
    // Changing the rate of a session that has played ends raw AAC (ADTS)
    // at once or stalls it, and skips or stalls m4a; a seek after it
    // stalls too. Reloading at the new rate and seeking back doesn't.
    double t = impl->engine->GetCurrentTime();
    bool playing = !impl->engine->IsPaused();
    impl->engine->Pause();
    impl->engine->SetDefaultPlaybackRate(rate);
    impl->engine->SetPlaybackRate(rate);
    impl->engine->Load();
    for (int i = 0; i < 250 && !impl->notify->errored.load() &&
         impl->engine->GetReadyState() < MF_MEDIA_ENGINE_READY_HAVE_METADATA; i++) {
        Sleep(2);
    }
    if (std::isfinite(t) && t > 0.0) {
        impl->engine->SetCurrentTime(t);
        for (int i = 0; i < 250 && impl->engine->IsSeeking(); i++) Sleep(2);
    }
    if (playing) impl->engine->Play();
}

bool AudioPlayer::isEOS() {
    return impl->notify && impl->notify->ended.load();
}

bool AudioPlayer::hasError() { return impl->hasError(); }
const char *AudioPlayer::lastError() { return impl->lastErrorBuf; }
void AudioPlayer::shutdown() { impl->shutdown(); }

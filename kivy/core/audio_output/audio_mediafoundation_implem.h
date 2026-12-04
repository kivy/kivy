/*
 * Audio provider implementation for Windows using Media Foundation.
 *
 * One IMFMediaEngine per sound, created in audio-only mode
 * (MF_MEDIA_ENGINE_AUDIOONLY): no window, no Direct3D device and no
 * video output. Sources are opened through the system IMFSourceResolver,
 * as in the video provider, so any format with an installed Media
 * Foundation source and decoder plays.
 *
 * This header is free of <windows.h> and the Media Foundation headers,
 * for the reason given in kivy/core/video/video_mediafoundation_implem.h:
 * their macros can corrupt Cython-generated C++ in the same translation
 * unit. All COM/MF state lives in MFAudioPlayerImpl, defined only in
 * audio_mediafoundation_implem.cpp, which setup.py compiles separately.
 */

#ifndef KIVY_AUDIO_MEDIAFOUNDATION_IMPLEM_H
#define KIVY_AUDIO_MEDIAFOUNDATION_IMPLEM_H

struct MFAudioPlayerImpl;  // defined only in audio_mediafoundation_implem.cpp

class AudioPlayer {
public:
    // Creates the engine and starts opening `url` (UTF-8: a local path or
    // a URL). Returns at once; use waitReady() to wait for the result.
    explicit AudioPlayer(const char *url);
    // Calls shutdown() if it wasn't called.
    ~AudioPlayer();

    // Blocks until Media Foundation reports the metadata as loaded (1),
    // an error (-1), or timeout_ms passes (0). The engine's events arrive
    // on a Media Foundation thread, so waiting here can't deadlock.
    // Returns -1 at once after shutdown().
    int waitReady(int timeout_ms);

    void play();
    void pause();
    // Pauses and goes back to position 0.
    void stop();
    void seek(double seconds);

    double position();
    // Seconds; 0 when unknown (NaN) or unbounded (live).
    double duration();
    // True once the source is open and has no finite duration: a live
    // stream, such as internet radio. Decided at the first call after the
    // metadata is loaded, so call it then.
    bool isLive();
    void setVolume(double v);
    void setLoop(bool loop);
    // Speed factor; Media Foundation keeps the pitch. After the first
    // play() this reloads the source and seeks back, blocking for about
    // 60 ms and pausing a playing sound for as long; a live stream
    // changes rate in place instead.
    void setRate(double rate);

    // True once the end was reached since the last play(). Never set
    // while looping. Cheap to poll every tick.
    bool isEOS();
    // True once setup failed or Media Foundation reported an error;
    // lastError() then says what went wrong.
    bool hasError();
    const char *lastError();

    // Stops event delivery, shuts the engine down and releases it.
    // Wakes a waitReady() in progress. Safe to call twice.
    void shutdown();

private:
    MFAudioPlayerImpl *impl;
};

#endif  /* KIVY_AUDIO_MEDIAFOUNDATION_IMPLEM_H */

'''
SDL3 audio provider
===================

This core audio implementation require SDL_mixer library.
It might conflict with any other library that are using SDL_mixer, such as
ffmpeg-android.

Supported formats depend on the decoders that SDL_mixer is compiled with:
wav, ogg, flac and mp3 on every platform. The Windows and Linux builds add
opus, wv, au, voc, aiff, tracker modules (mod, xm, it, s3m and others) and
game music (spc, nsf, vgm and others); the Android build adds au, voc and
aiff. aiff needs SDL3_mixer 3.2.2 or newer. MIDI isn't played by this
provider.

The audio device opens when the first SDL3 sound is loaded, not when Kivy
checks which formats SDL3 supports. If it can't be opened, loading raises
:class:`~kivy.core.audio_output.SoundLoadError`, so
:class:`~kivy.core.audio_output.SoundLoader` tries the next provider.

iOS audio session
-----------------

On iOS, opening the audio device sets the app's audio session category. By
default SDL uses ``AVAudioSessionCategoryPlayback`` with the options to mix
with and duck other apps' audio, so Kivy sounds play even when the silent
switch is on. Set the ``KIVY_AUDIO_CATEGORY`` environment variable before
the first sound is loaded to choose another category:

- ``ambient``: silenced by the silent switch, mixes with other apps' audio.
- ``soloambient``: silenced by the silent switch, stops other apps' audio.
- ``playback``: the same as the default. SDL removes the option to mix with
  other apps' audio but adds the one to duck it, and iOS sets mixing again
  whenever ducking is set.
- ``playandrecord``: for apps that also record audio.

.. versionchanged:: 3.0.0
    Looping is gapless and no longer dispatches ``on_stop`` and ``on_play``
    on every pass. :meth:`~kivy.core.audio_output.Sound.play` no longer
    dispatches ``on_stop`` when the sound wasn't playing. Added
    ``KIVY_AUDIO_CATEGORY``. Sounds can be paused; the end of a sound
    dispatches ``on_eos`` before ``on_stop``; a file that can't be read
    raises :class:`~kivy.core.audio_output.SoundLoadError`, and one that
    fails to play dispatches ``on_error``. :meth:`unload` frees the audio
    data and the mixer track at once.
'''

__all__ = ('SoundSDL3',)

include "../../../kivy/lib/sdl3.pxi"

from libc.stdlib cimport calloc, free

from kivy.core.audio_output import (
    Sound, SoundLoader, SoundLoadError, _audio_category)
from kivy.logger import Logger
from kivy.clock import Clock

cdef MIX_Mixer *mixer_instance = NULL
cdef bint mix_library_ready = False
_mixer_error = None


cdef str sdl_error():
    return (<bytes>SDL_GetError()).decode('utf-8', 'replace')

# SDL3_mixer decoder names (src/decoder_*.c) and the extensions each plays.
# XMP and GME lists: the formats libxmp 4.7 and game-music-emu 0.6.4 read as
# SDL3_mixer builds them (without zlib, so no .vgz).
DECODER_EXTENSIONS = {
    'WAV': ('wav',),
    'VORBIS': ('ogg', 'oga'),
    'STBVORBIS': ('ogg', 'oga'),
    'OPUS': ('opus',),
    'FLAC': ('flac',),
    'DRFLAC': ('flac',),
    'MPG123': ('mp3',),
    'DRMP3': ('mp3',),
    'AIFF': ('aiff', 'aif'),
    'AU': ('au',),
    'VOC': ('voc',),
    'WAVPACK': ('wv',),
    'XMP': ('mod', 'xm', 'it', 's3m', 'mtm', 'stm', '669', 'far', 'med',
            'okt', 'ult', 'umx'),
    'GME': ('spc', 'nsf', 'nsfe', 'gbs', 'gym', 'hes', 'kss', 'sap', 'vgm',
            'ay'),
}

# SINEWAVE and RAW don't read files. TIMIDITY and FLUIDSYNTH play MIDI,
# which Kivy doesn't offer through SDL3.
IGNORED_DECODERS = frozenset(('SINEWAVE', 'RAW', 'TIMIDITY', 'FLUIDSYNTH'))

# Before 3.2.2, SDL3_mixer's AIFF decoder doesn't report the duration, so
# length would be negative; other providers get AIFF files instead.
AIFF_MIN_MIXER_VERSION = 3002002


def decoder_extensions(decoder_names, mixer_version):
    '''Extensions to claim for SDL3_mixer's decoder names, given its
    version (``MIX_Version()``).'''
    extensions = set()
    for name in decoder_names:
        if name in IGNORED_DECODERS:
            continue
        if name == 'AIFF' and mixer_version < AIFF_MIN_MIXER_VERSION:
            continue
        if name not in DECODER_EXTENSIONS:
            Logger.warning(
                'SoundSDL3: Unrecognized audio decoder: %s, you might want '
                'to report this to Kivy developers to add support for this '
                'format.' % name)
            continue
        extensions.update(DECODER_EXTENSIONS[name])
    return sorted(extensions)


cdef bint mix_init_library():
    global mix_library_ready

    if mix_library_ready:
        return True

    if not SDL_Init(SDL_INIT_AUDIO):
        Logger.critical('AudioSDL3: Unable to initialize SDL: {}'.format(
                        SDL_GetError()))
        return False

    if not MIX_Init():
        Logger.critical('AudioSDL3: Unable to initialize SDL_mixer: {}'.format(
                        SDL_GetError()))
        return False

    mix_library_ready = True
    return True


cdef set_audio_category_hint():
    name = _audio_category()
    if name is not None:
        SDL_SetHint(b'SDL_AUDIO_CATEGORY', <bytes>name.encode())


cdef bint mix_open_device():
    cdef SDL_AudioSpec desired_spec
    global mixer_instance, _mixer_error

    if mixer_instance != NULL:
        return True

    if not mix_init_library():
        _mixer_error = 'Unable to initialize SDL audio: {}'.format(
            sdl_error())
        return False

    # SDL reads the hint when it opens the device.
    set_audio_category_hint()

    desired_spec.freq = 44100
    desired_spec.format = SDL_AUDIO_S16
    desired_spec.channels = 2
    mixer_instance = MIX_CreateMixerDevice(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, &desired_spec)
    if mixer_instance == NULL:
        _mixer_error = 'Unable to open the audio device: {}'.format(
            sdl_error())
        Logger.critical('AudioSDL3: {}'.format(_mixer_error))
        return False

    return True

# Looping is done by restarting the track from its stopped callback, which
# SDL_mixer allows and which leaves no gap, rather than with
# MIX_PROP_PLAY_LOOPS_NUMBER: given audio that decodes to nothing (a damaged
# FLAC file), an endless SDL_mixer loop retries forever on the audio thread
# while holding the lock every MIX_ call needs. A pass is repeated only if
# it produced audio. Both callbacks run on the audio thread.
ctypedef struct _LoopState:
    int loop
    int produced


cdef void _on_raw_audio(void *userdata, MIX_Track *track,
                        const SDL_AudioSpec *spec, float *pcm,
                        int samples) noexcept nogil:
    if samples > 0:
        (<_LoopState *>userdata).produced = 1


cdef void _on_track_stopped(void *userdata, MIX_Track *track) noexcept nogil:
    cdef _LoopState *state = <_LoopState *>userdata
    if state.loop and state.produced:
        state.produced = 0
        MIX_PlayTrack(track, 0)


cdef class _SDL3AudioTrack:
    """
    This container explicitly maps audio and a track together, as we do
    not need a complex mixer management.

    load_audio() creates the audio and a track on the mixer that plays it;
    release() destroys both, and so does deallocation.
    """

    cdef MIX_Audio *audio
    cdef MIX_Track *track
    cdef _LoopState *loop_state

    def __cinit__(self):
        self.audio = NULL
        self.track = NULL
        self.loop_state = <_LoopState *>calloc(1, sizeof(_LoopState))
        if self.loop_state == NULL:
            raise MemoryError()

    def __dealloc__(self):
        self._release()
        free(self.loop_state)
        self.loop_state = NULL

    cdef void _release(self):
        if self.track != NULL:
            self.loop_state.loop = 0
            MIX_StopTrack(self.track, 0)
            MIX_DestroyTrack(self.track)
            self.track = NULL
        if self.audio != NULL:
            MIX_DestroyAudio(self.audio)
            self.audio = NULL

    def release(self):
        self._release()

    def is_playing(self):
        if not self.is_audio_set():
            return False
        return MIX_TrackPlaying(self.track)

    def is_paused(self):
        if not self.is_audio_set():
            return False
        return MIX_TrackPaused(self.track)

    def is_audio_set(self):
        return self.audio != NULL and self.track != NULL

    def load_audio(self, source):
        '''Raises SoundLoadError when the audio device can't be opened or
        the file can't be read.'''
        self._release()
        if not mix_open_device():
            raise SoundLoadError(_mixer_error)
        if not isinstance(source, bytes):
            source = source.encode('UTF-8')
        self.audio = MIX_LoadAudio(mixer_instance, <char *><bytes>source, False)
        if self.audio == NULL:
            raise SoundLoadError(sdl_error())

        # A decoder that always knows the length of a good file (Vorbis)
        # reports 0 frames for some damaged ones; an unknown length is
        # negative.
        if MIX_GetAudioDuration(self.audio) == 0:
            self._release()
            raise SoundLoadError('The file has no audio frames')

        self.track = MIX_CreateTrack(mixer_instance)
        if self.track == NULL or not MIX_SetTrackAudio(self.track, self.audio):
            error = sdl_error()
            self._release()
            raise SoundLoadError(error)
        self.loop_state.loop = 0
        MIX_SetTrackRawCallback(self.track, _on_raw_audio, self.loop_state)
        MIX_SetTrackStoppedCallback(self.track, _on_track_stopped,
                                    self.loop_state)

    def set_volume(self, volume):
        if not self.is_audio_set():
            return
        MIX_SetTrackGain(self.track, volume)

    def set_pitch(self, pitch):
        if not self.is_audio_set():
            return
        if not MIX_SetTrackFrequencyRatio(self.track, pitch):
            Logger.warning("SoundSDL3: Error setting pitch: %s" % SDL_GetError())
    
    def play(self, bint loop=False, position=0):
        cdef SDL_PropertiesID options = 0
        cdef bint started
        if not self.is_audio_set():
            return
        if position:
            options = SDL_CreateProperties()
            SDL_SetNumberProperty(
                options, b'SDL_mixer.play.start_frame',
                MIX_AudioMSToFrames(self.audio, int(position * 1000)))
        self.loop_state.produced = 0
        self.loop_state.loop = loop
        started = MIX_PlayTrack(self.track, options)
        if options:
            SDL_DestroyProperties(options)
        if not started:
            self.loop_state.loop = 0
            return False
        return True

    def set_loop(self, bint loop):
        self.loop_state.loop = loop

    def stop(self):
        if not self.is_audio_set():
            return
        self.loop_state.loop = 0
        return MIX_StopTrack(self.track, 0)

    def pause(self):
        if not self.is_audio_set():
            return
        if not MIX_PauseTrack(self.track):
            Logger.warning("SoundSDL3: Error pausing: %s" % sdl_error())

    def resume(self):
        if not self.is_audio_set():
            return
        if not MIX_ResumeTrack(self.track):
            Logger.warning("SoundSDL3: Error resuming: %s" % sdl_error())

    def seek(self, position):
        if not self.is_audio_set():
            return False
        new_position_frame = MIX_AudioMSToFrames(self.audio, int(position * 1000))
        if not MIX_SetTrackPlaybackPosition(self.track, new_position_frame):
            Logger.warning("SoundSDL3: Error seeking: %s" % SDL_GetError())
            return False
        return True

    def get_pos(self):
        if not self.is_audio_set():
            return 0
        current_position_frames = MIX_GetTrackPlaybackPosition(self.track)
        return MIX_AudioFramesToMS(self.audio, current_position_frames) / 1000.0
    
    def _get_audio_length_frames(self):
        if not self.is_audio_set():
            return 0
        return MIX_GetAudioDuration(self.audio)

    def get_audio_length(self):
        if not self.is_audio_set():
            return 0
        audio_length_frames = self._get_audio_length_frames()
        # MIX_DURATION_UNKNOWN (-1) or MIX_DURATION_INFINITE (-2), e.g. the
        # AIFF decoder never reports a duration.
        if audio_length_frames < 0:
            return 0
        return MIX_AudioFramesToMS(self.audio, audio_length_frames) / 1000.0


class SoundSDL3(Sound):
    _provider_name = 'sdl3'

    @staticmethod
    def extensions():
        if not mix_init_library():
            return []
        cdef int decoders_num = MIX_GetNumAudioDecoders()
        cdef char* decoder
        names = []
        for i in range(decoders_num):
            decoder = <char *>MIX_GetAudioDecoder(i)
            names.append(decoder.decode('utf-8'))
        return decoder_extensions(names, MIX_Version())

    def __init__(self, **kwargs):
        self._check_play_ev = None
        self._audiotrack = _SDL3AudioTrack()
        super(SoundSDL3, self).__init__(**kwargs)

    # The track ends on the audio thread, up to 0.1 s before _check_play()
    # notices. Until then state is still 'play', so seek() and pause() check
    # whether the track has already ended.

    def _check_play(self, dt):
        if self._audiotrack.is_playing() or self._audiotrack.is_paused():
            return
        self._check_play_ev = None
        self._do_eos()
        return False

    def _start_check(self):
        # Only while playing: the Clock holds a strong reference to self.
        if self._check_play_ev is None:
            self._check_play_ev = Clock.schedule_interval(
                self._check_play, 0.1)

    def _cancel_check(self):
        if self._check_play_ev is not None:
            self._check_play_ev.cancel()
            self._check_play_ev = None

    def _get_length(self):
        return self._audiotrack.get_audio_length()

    def on_pitch(self, instance, value):
        self._audiotrack.set_pitch(value)

    def on_loop(self, instance, value):
        self._audiotrack.set_loop(value)

    def play(self):
        self.stop()
        if not self._audiotrack.is_audio_set():
            return

        self._audiotrack.set_volume(self.volume)

        if not self._audiotrack.play(self.loop):
            error = sdl_error()
            self._audiotrack.stop()
            self._do_error('Unable to play: {}'.format(error))
            return
        self._start_check()
        super(SoundSDL3, self).play()

    def stop(self):
        self._audiotrack.stop()
        self._cancel_check()
        super(SoundSDL3, self).stop()

    def pause(self):
        if self.state != 'play':
            return
        self._audiotrack.pause()
        self._cancel_check()
        if not self._audiotrack.is_paused():
            # Already ended: nothing is left to pause.
            self._do_eos()
            return
        super(SoundSDL3, self).pause()

    def resume(self):
        if self.state != 'pause':
            return
        self._audiotrack.resume()
        self._start_check()
        super(SoundSDL3, self).resume()

    def load(self):
        self.unload()
        if self.source is None:
            return
        try:
            self._audiotrack.load_audio(self.source)
        except SoundLoadError as e:
            Logger.debug('AudioSDL3: Unable to load {}: {}'.format(
                self.source, e))
            raise
        self._audiotrack.set_volume(self.volume)
        self._audiotrack.set_pitch(self.pitch)

    def seek(self, position):
        if not self._audiotrack.seek(position) or self.state != 'play':
            return
        if not self._audiotrack.is_playing():
            # Already ended, and seeking doesn't start the track again. Play
            # on from the new position; marking the start without playing
            # would make _do_eos() take the end for damaged data.
            if not self._audiotrack.play(self.loop, position):
                return
        self._mark_start(position)

    def get_pos(self):
        return self._audiotrack.get_pos()

    def unload(self):
        self.stop()
        self._audiotrack.release()
        super(SoundSDL3, self).unload()

    def on_volume(self, instance, volume):
        self._audiotrack.set_volume(volume)

SoundLoader.register(SoundSDL3)

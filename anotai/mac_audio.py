"""macOS capture adapters for PortAudio and ScreenCaptureKit."""
from __future__ import annotations

import ctypes as c
import threading
from array import array
from functools import cache

import sounddevice as sd


def devices():
    return {
        "mics": [{"id": i, "name": dev["name"]} for i, dev in enumerate(sd.query_devices())
                 if dev["max_input_channels"] > 0],
        "loops": [],
    }


class Microphone:
    def __init__(self, index, submit, warning):
        device = sd.query_devices(index, "input")
        self.rate = int(device["default_samplerate"])

        def callback(data, frames, timing, status):
            if status.input_overflow:
                self.overflow = True
            submit("me", bytes(data))

        self.overflow = False
        self.warning = warning
        self.stream = sd.RawInputStream(device=index, channels=1, dtype="int16",
                                        samplerate=self.rate, callback=callback)

    def start_stream(self):
        try:
            self.stream.start()
        except sd.PortAudioError as exc:
            raise RuntimeError(str(exc)) from exc

    def stop_stream(self):
        try:
            self.stream.stop()
        except sd.PortAudioError as exc:
            raise RuntimeError(str(exc)) from exc
        if self.overflow:
            self.warning("Alguns quadros do microfone foram descartados.")
            self.overflow = False

    def is_active(self):
        return self.stream.active

    def close(self):
        try:
            self.stream.close()
        except sd.PortAudioError as exc:
            self.warning(str(exc))


class AudioFormat(c.Structure):
    _fields_ = [("rate", c.c_double), ("format", c.c_uint32), ("flags", c.c_uint32),
                ("bytes_per_packet", c.c_uint32), ("frames_per_packet", c.c_uint32),
                ("bytes_per_frame", c.c_uint32), ("channels", c.c_uint32),
                ("bits", c.c_uint32), ("reserved", c.c_uint32)]


class AudioBuffer(c.Structure):
    _fields_ = [("channels", c.c_uint32), ("size", c.c_uint32), ("data", c.c_void_p)]


class MonoBufferList(c.Structure):
    _fields_ = [("count", c.c_uint32), ("buffer", AudioBuffer)]


class SampleReader:
    def __init__(self, rate):
        core = c.CDLL("/System/Library/Frameworks/CoreMedia.framework/CoreMedia")
        self.rate = rate
        self.samples = core.CMSampleBufferGetNumSamples
        self.samples.argtypes, self.samples.restype = [c.c_void_p], c.c_long
        self.description = core.CMSampleBufferGetFormatDescription
        self.description.argtypes, self.description.restype = [c.c_void_p], c.c_void_p
        self.format = core.CMAudioFormatDescriptionGetStreamBasicDescription
        self.format.argtypes, self.format.restype = [c.c_void_p], c.POINTER(AudioFormat)
        self.copy = core.CMSampleBufferCopyPCMDataIntoAudioBufferList
        self.copy.argtypes = [c.c_void_p, c.c_int32, c.c_int32, c.POINTER(MonoBufferList)]
        self.copy.restype = c.c_int32

    def pcm(self, sample):
        frames = self.samples(sample)
        desc = self.description(sample)
        if frames <= 0 or not desc:
            return b""
        spec = self.format(desc)
        if not spec:
            return b""
        fmt = spec.contents
        if (fmt.format != int.from_bytes(b"lpcm", "big") or fmt.rate != self.rate
                or fmt.channels != 1 or fmt.flags & 2):
            raise ValueError("O ScreenCaptureKit retornou um formato de áudio inesperado.")
        data = c.create_string_buffer(frames * fmt.bytes_per_frame)
        buffers = MonoBufferList(1, AudioBuffer(1, len(data), c.addressof(data)))
        if self.copy(sample, 0, frames, c.byref(buffers)):
            raise OSError("Não foi possível ler o buffer de áudio do computador.")
        if fmt.bits == 16 and fmt.flags & 4:
            return data.raw
        if fmt.bits == 32 and fmt.flags & 1:
            samples = array("f", data.raw)
            return array("h", (int(max(-1.0, min(1.0, x)) * 32767) for x in samples)).tobytes()
        raise ValueError("O ScreenCaptureKit retornou um formato PCM incompatível.")


def await_callback(start, unpack):
    received = threading.Event()
    values = []

    def complete(*args):
        values.extend(args)
        received.set()

    start(complete)
    if not received.wait(12):
        raise RuntimeError("O macOS não respondeu à solicitação de captura.")
    result, error = unpack(values)
    if error is not None:
        from ScreenCaptureKit import SCStreamErrorDomain, SCStreamErrorUserDeclined

        if error.domain() == SCStreamErrorDomain and error.code() == SCStreamErrorUserDeclined:
            raise RuntimeError("Permita o anotAI em Gravação de Tela e Áudio do Sistema nos Ajustes do Mac "
                               "e reabra o aplicativo.")
        raise RuntimeError(error.localizedDescription())
    return result


@cache
def audio_output_type():
    import objc
    import ScreenCaptureKit as sc
    from CoreMedia import CMSampleBufferDataIsReady
    from Foundation import NSObject

    class AnotAISystemAudioOutput(NSObject, protocols=[
        objc.protocolNamed("SCStreamOutput"), objc.protocolNamed("SCStreamDelegate"),
    ]):
        def stream_didOutputSampleBuffer_ofType_(self, stream, sample, output_type):
            if output_type != sc.SCStreamOutputTypeAudio or self.failure or not CMSampleBufferDataIsReady(sample):
                return
            try:
                data = self.reader.pcm(objc.pyobjc_id(sample))
                if data:
                    self.submit("them", data)
            except (ValueError, OSError, TypeError) as exc:
                self.failure = str(exc)
                self.warning(self.failure)

        def stream_didStopWithError_(self, stream, error):
            self.failure = error.localizedDescription()
            self.warning("Captura do áudio do computador interrompida: " + self.failure)

    return AnotAISystemAudioOutput


class SystemAudio:
    rate = 48000

    def __init__(self, submit, warning):
        import ScreenCaptureKit as sc
        from CoreMedia import CMTimeMake

        content = await_callback(
            lambda done: sc.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_(
                True, True, done),
            lambda values: values,
        )
        displays = content.displays()
        if not displays:
            raise RuntimeError("O macOS não disponibilizou uma tela para capturar o áudio.")
        capture_filter = sc.SCContentFilter.alloc().initWithDisplay_excludingWindows_(displays[0], [])
        config = sc.SCStreamConfiguration.alloc().init()
        config.setCapturesAudio_(True)
        config.setExcludesCurrentProcessAudio_(True)
        config.setSampleRate_(self.rate)
        config.setChannelCount_(1)
        # ScreenCaptureKit also produces a minimal screen stream. Its frames are discarded.
        config.setWidth_(16)
        config.setHeight_(16)
        config.setMinimumFrameInterval_(CMTimeMake(1, 2))
        config.setShowsCursor_(False)
        self.output = audio_output_type().alloc().init()
        self.output.reader = SampleReader(self.rate)
        self.output.submit = submit
        self.output.warning = warning
        self.output.failure = ""
        self.active = False
        self.warning = warning
        self.stream = sc.SCStream.alloc().initWithFilter_configuration_delegate_(capture_filter, config, self.output)
        self.outputs = []
        try:
            for kind in (sc.SCStreamOutputTypeAudio, sc.SCStreamOutputTypeScreen):
                ok, error = self.stream.addStreamOutput_type_sampleHandlerQueue_error_(self.output, kind, None, None)
                if not ok:
                    raise RuntimeError(error.localizedDescription() if error else "Falha ao configurar o áudio.")
                self.outputs.append(kind)
        except BaseException:
            self.close()
            raise

    def start_stream(self):
        self.output.failure = ""
        await_callback(self.stream.startCaptureWithCompletionHandler_, lambda values: (None, values[0]))
        self.active = True

    def stop_stream(self):
        await_callback(self.stream.stopCaptureWithCompletionHandler_, lambda values: (None, values[0]))
        self.active = False

    def is_active(self):
        return self.active

    def close(self):
        try:
            if self.active:
                self.stop_stream()
        except RuntimeError as exc:
            self.warning(str(exc))
        finally:
            for kind in self.outputs:
                self.stream.removeStreamOutput_type_error_(self.output, kind, None)
            self.outputs.clear()


def open_source(speaker, index, submit, warning):
    try:
        source = Microphone(index, submit, warning) if speaker == "me" else SystemAudio(submit, warning)
    except sd.PortAudioError as exc:
        raise RuntimeError(str(exc)) from exc
    return source, source.rate, 1

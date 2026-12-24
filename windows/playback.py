"""Windows WASAPI loopback. Never open a microphone as fallback."""
def blocks():
    import pyaudiowpatch as pa
    import soxr
    import numpy as np
    with pa.PyAudio() as audio:
        dev=audio.get_default_wasapi_loopback()
        if not dev["isLoopbackDevice"]:
            raise RuntimeError("Select a Windows playback device with loopback support.")
        rate=int(dev["defaultSampleRate"])
        channels=int(dev["maxInputChannels"])
        resampler=soxr.ResampleStream(rate,16000,1,dtype="float32")
        size=rate//5
        stream=audio.open(format=pa.paFloat32,channels=channels,rate=rate,input=True,
                          input_device_index=dev["index"],frames_per_buffer=size)
        try:
            while True:
                data=stream.read(size,exception_on_overflow=False)
                mono=np.frombuffer(data,np.float32).reshape(-1,channels).mean(axis=1)
                yield resampler.resample_chunk(mono)
        finally:
            stream.close()

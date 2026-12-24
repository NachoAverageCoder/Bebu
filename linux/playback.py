"""Mint PulseAudio / PipeWire playback monitor."""
def blocks():
    import numpy as np
    import subprocess as sp
    sink=sp.check_output(["pactl","get-default-sink"],text=True).strip()
    with sp.Popen(["parec","-d",sink+".monitor","--format=s16le","--channels=1",
                   "--rate=16000","--latency-msec=60"],stdout=sp.PIPE) as proc:
        try:
            while raw:=proc.stdout.read(6400):
                yield np.frombuffer(raw,"<i2").astype(np.float32)/32768
            raise RuntimeError("Audio output disconnected. Restart Bebu.")
        finally:
            proc.terminate()

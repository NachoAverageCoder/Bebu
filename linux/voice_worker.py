"""Runs inside the installed Mimvox VoxCPM environment. PCM stays in pipes."""
import sys,json,contextlib
from pathlib import Path
out=sys.stdout.buffer
with contextlib.redirect_stdout(sys.stderr):
    import numpy as np
    import torch
    torch.set_num_threads(4)
    from voxcpm import VoxCPM
    root=Path.home()/".local/share/mimvox"
    model=None
    signature=cache=None
    for request in sys.stdin:
        try:
            data=json.loads(request)
            if model is None:
                model=VoxCPM(str(root/"runtime/models/voxcpm"),enable_denoiser=False,
                             optimize=False,device="cuda")
            else:
                model.tts_model.to("cuda")
            voice=data["voice"]
            new_signature=(voice,Path(voice).stat().st_mtime_ns) if voice else None
            with torch.inference_mode():
                if new_signature!=signature:
                    cache=model.tts_model.build_prompt_cache(reference_wav_path=voice) if voice else None
                    signature=new_signature
                chunks=model.tts_model.generate_with_prompt_cache_streaming(
                    target_text=data["text"],prompt_cache=cache,
                    inference_timesteps=data.get("steps",5),max_len=800)
                audible=False
                for wav,_,_ in chunks:
                    samples=wav.float().cpu().numpy().reshape(-1)
                    if not samples.size or not np.isfinite(samples).all():
                        raise RuntimeError("Invalid audio")
                    audible=audible or abs(samples).max()>.0001
                    raw=(samples.clip(-1,1)*32767).astype("<i2").tobytes()
                    rate=model.tts_model.sample_rate
                    out.write(f"{rate} {len(raw)}\n".encode()+raw)
                    out.flush()
                if not audible:
                    raise RuntimeError("Empty speech")
            model.tts_model.to("cpu")
            torch.cuda.empty_cache()
            out.write(b"DONE\n")
            out.flush()
        except Exception as exc:
            import traceback
            traceback.print_exc()
            out.write(b"OOM\n" if "out of memory" in str(exc).lower() else b"ERROR\n")
            out.flush()
            break

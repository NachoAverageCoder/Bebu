"""Shared CPU and GPU speech decoding."""
def decode(model, audio, source, job, final=True):
    parts, info = model.transcribe(audio, language=None if source=="auto" else source, task=job,
        beam_size=4 if final else 1, temperature=0, condition_on_previous_text=False,
        without_timestamps=True, max_new_tokens=90, no_speech_threshold=.75)
    return " ".join(p.text.strip() for p in parts if p.avg_logprob > -1.65), info.language

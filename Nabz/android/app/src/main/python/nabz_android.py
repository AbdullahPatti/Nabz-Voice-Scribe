"""Bridge from the Android app to the unchanged Nabz pipeline (app/pipeline.py). The Java side passes the file
paths it unpacked; nothing here changes how a note is written or checked."""
import json
import os

from pipeline import Pipeline

_PIPE = None


def init(cfg_json):
    global _PIPE
    _PIPE = Pipeline(json.loads(cfg_json))
    return "ok"


def run(wav_path):
    try:
        return json.dumps(_PIPE.run(wav_path), ensure_ascii=False)
    except Exception as e:  # report to the screen, never crash the app
        return json.dumps({"error": f"{type(e).__name__}: {e}"})
    finally:
        try:
            os.remove(wav_path)  # the dictation is not kept
        except OSError:
            pass

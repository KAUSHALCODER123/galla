"""Content Studio Dubbing API: dubs a Hindi how-to video into other Indian languages.

    .venv/Scripts/python -m content_studio.dubbing_api web/public/howto/hi.mp4 <folder> ta-IN te-IN
    .venv/Scripts/python -m content_studio.dubbing_api web/public/howto/fix-hi.mp4 <folder> kn-IN

Writes the new voice and its subtitles for each language into the folder. This is how the sound of the videos in
web/public/howto/ was made, except hi.mp4 and fix-hi.mp4, which are the originals. Odia is or-IN here. Needs SARVAM_API_KEY and costs money:
Sarvam charges for each minute in each language.
"""
import sys
import time
from pathlib import Path

import httpx

from galla.config import load

DUBBING = "https://api.sarvam.ai/dubbing/jobs"  # https://docs.sarvam.ai/creative/api/dubbing/overview
GIVE_UP_AFTER = 600


def data(response: httpx.Response) -> dict:
    if response.is_error:
        sys.exit(f"Sarvam said {response.status_code}: {response.text[:300]}")
    return response.json()["data"]


def dub(video: Path, folder: Path, languages: list[str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    sarvam = httpx.Client(headers={"api-subscription-key": load().sarvam_api_key}, timeout=60)
    job = data(sarvam.post(DUBBING, json={
        "job_name": f"galla-{video.stem}", "src_lang": "hi-IN", "target_langs": languages, "num_speakers": 1,
        # Everyday words. Kannada needed "formal": the everyday dub said a hummed yes, which Galla does not accept.
        "register": "formal" if languages == ["kn-IN"] else "common-indic",
        "export_options": ["audio_vocals", "vtt"],
    }))
    print("job", job["job_id"])
    upload = httpx.put(job["upload_url"], content=video.read_bytes(), timeout=120,
                       headers={"x-ms-blob-type": "BlockBlob", "Content-Type": "video/mp4"})
    upload.raise_for_status()
    data(sarvam.post(f"{DUBBING}/{job['job_id']}/start"))
    started = time.monotonic()
    while time.monotonic() - started < GIVE_UP_AFTER:
        time.sleep(5)
        if data(sarvam.get(f"{DUBBING}/{job['job_id']}/live-status"))["status"] in ("failed", "deleted"):
            sys.exit("The dub failed.")
        exports = data(sarvam.get(f"{DUBBING}/{job['job_id']}/export-status", params={"limit": 100}))["exports"]
        if len(exports) >= 2 * len(languages) and all(e["status"] in ("completed", "failed") for e in exports):
            for e in (e for e in exports if e["status"] == "completed"):
                file = folder / f"{e['target_language']}.{'vtt' if e['export_type'] == 'vtt' else 'wav'}"
                file.write_bytes(httpx.get(e["download_url"], timeout=120).content)
                print("wrote", file)
            return
    sys.exit("The dub took too long.")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    dub(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:])

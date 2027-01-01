"""MiniMax H3 through the ImagineArt API: start frame (imagineart-2.0), then image-to-video (minimax-h3-frames).

pip install requests, set IMAGINE_API_KEY, then: python examples/python.py

Each generation's id is printed as soon as it starts. If the script stops before the clip is ready, pick the
same job up again, without paying for a new one: python examples/python.py GENERATION_ID

Optional: IMAGINE_TIMEOUT, seconds to wait for each generation (default 900); IMAGINE_POLL_INTERVAL, seconds
between checks (default 5); IMAGINE_BASE_URL, another server, for tests.
"""
import os
import sys
import time

import requests

API = os.environ.get("IMAGINE_BASE_URL") or "https://api.imagine.art/v1"
TIMEOUT = float(os.environ.get("IMAGINE_TIMEOUT") or 900)
INTERVAL = float(os.environ.get("IMAGINE_POLL_INTERVAL") or 5)
KEY = os.environ.get("IMAGINE_API_KEY") or sys.exit("Set IMAGINE_API_KEY (see .env.example)")
HEADERS = {"Authorization": f"Bearer {KEY}"}

FRAME_PROMPT = "Real 35mm film still, eye-level medium-wide shot on an old subway platform, the camera facing straight across the platform toward the far tiled wall, so the train track runs horizontally from the left edge of the frame to the right edge behind him. In the foreground on the platform a busker in his mid 30s with a short beard and a dark wool beanie, wearing a worn brown corduroy jacket, sits on a small stool on the left third of the frame playing an acoustic guitar, an open plain guitar case at his feet. Behind him the platform edge with a painted safety line, then the empty track bed running left to right, then the white old ceramic tile wall. Cool fluorescent light mixed with warm light. Kodak Vision3 500T grain, muted true-to-life colour, real skin texture with pores, real wood and fabric. Correct hands with five fingers each on the strings and frets. No text, no station names, no signs, no logos on the guitar, no watermarks, no CGI sheen, no HDR."
VIDEO_PROMPT = "A busker plays acoustic guitar on the subway platform while a real subway train rushes past on the track behind him from left to right, its lit windows streaking by; he keeps playing. Locked-off camera, real 35mm film look, correct hands on the strings, no text. Sound: guitar on the left channel, the train panning left to right."


def explain(response):
    """The status code with the API's own message, such as being out of credits."""
    try:
        body = response.json()
        return f"HTTP {response.status_code}: {body.get('message') or body.get('error') or response.reason}"
    except (ValueError, AttributeError):
        return f"HTTP {response.status_code}: {response.reason}"


def start(kind, body):
    """Starts a generation and returns its id. Never sent twice: a lost answer may still be a paid job."""
    try:
        r = requests.post(f"{API}/{kind}/generate", json=body, headers=HEADERS, timeout=60)
    except requests.RequestException as error:
        sys.exit(f"No answer to the {kind} request, so it may have started. Check your history before "
                 f"running this again. ({error})")
    if not r.ok:
        sys.exit(f"The {kind} request was refused. {explain(r)}")
    gen_id = r.json()["data"]["id"]
    print(f"{kind} generation: {gen_id}", file=sys.stderr)
    return gen_id


def wait_for(gen_id):
    """Checks until the generation is ready. A dropped connection, 429 or 5xx is not the end of the job."""
    deadline = time.monotonic() + TIMEOUT
    while True:
        try:
            r = requests.get(f"{API}/generations/{gen_id}/status", headers=HEADERS, timeout=30)
        except requests.RequestException as error:
            problem = error
        else:
            if r.ok:
                problem = None
                data = r.json()["data"]
                if data["status"] == "completed":
                    return data
                if data["status"] == "failed":
                    sys.exit(f"generation {gen_id} failed")
            elif r.status_code == 429 or r.status_code >= 500:
                problem = explain(r)
            else:
                sys.exit(f"Could not check generation {gen_id}. {explain(r)}")
        if problem:
            print(f"Check failed, trying again. {problem}", file=sys.stderr)
        if time.monotonic() + INTERVAL > deadline:
            sys.exit(f"Not ready after {TIMEOUT:g} s, but it may still finish. Pick it up with: "
                     f"python examples/python.py {gen_id}")
        time.sleep(INTERVAL)


if len(sys.argv) > 1:
    done = wait_for(sys.argv[1])
    print((done.get("videos") or done["images"])[0]["url"])
    sys.exit()

frame = wait_for(start("image", {"model": "imagineart-2.0", "input": {"prompt": FRAME_PROMPT, "aspect_ratio": "16:9"}}))
frame_url = frame["images"][0]["url"]
print("start frame:", frame_url)

clip = wait_for(start("video", {"model": "minimax-h3-frames", "input": {"image_url": frame_url, "prompt": VIDEO_PROMPT, "duration": 6, "resolution": "768P"}}))
print("video:", clip["videos"][0]["url"])

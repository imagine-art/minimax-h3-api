#!/usr/bin/env bash
# MiniMax H3 through the ImagineArt API: start frame (imagineart-2.0), then image-to-video (minimax-h3-frames).
# Needs IMAGINE_API_KEY, curl and jq. Run: bash examples/curl.sh
# Each generation's id is printed as soon as it starts. If the script stops before the clip is ready, pick
# the same job up again, without paying for a new one: bash examples/curl.sh GENERATION_ID
# Optional: IMAGINE_TIMEOUT, seconds to wait for each generation (default 900); IMAGINE_POLL_INTERVAL,
# seconds between checks (default 5); IMAGINE_BASE_URL, another server, for tests.
set -euo pipefail
: "${IMAGINE_API_KEY:?Set IMAGINE_API_KEY (see .env.example)}"
API=${IMAGINE_BASE_URL:-https://api.imagine.art/v1}
TIMEOUT=${IMAGINE_TIMEOUT:-900}
INTERVAL=${IMAGINE_POLL_INTERVAL:-5}
FRAME_PROMPT="Real 35mm film still, eye-level medium-wide shot on an old subway platform, the camera facing straight across the platform toward the far tiled wall, so the train track runs horizontally from the left edge of the frame to the right edge behind him. In the foreground on the platform a busker in his mid 30s with a short beard and a dark wool beanie, wearing a worn brown corduroy jacket, sits on a small stool on the left third of the frame playing an acoustic guitar, an open plain guitar case at his feet. Behind him the platform edge with a painted safety line, then the empty track bed running left to right, then the white old ceramic tile wall. Cool fluorescent light mixed with warm light. Kodak Vision3 500T grain, muted true-to-life colour, real skin texture with pores, real wood and fabric. Correct hands with five fingers each on the strings and frets. No text, no station names, no signs, no logos on the guitar, no watermarks, no CGI sheen, no HDR."
VIDEO_PROMPT="A busker plays acoustic guitar on the subway platform while a real subway train rushes past on the track behind him from left to right, its lit windows streaking by; he keeps playing. Locked-off camera, real 35mm film look, correct hands on the strings, no text. Sound: guitar on the left channel, the train panning left to right."

stop() { echo "$*" >&2; exit 1; }

# Sets code (000 when there was no answer) and body.
request() {
  local answer
  answer=$(curl -sS -w '\n%{http_code}' -H "Authorization: Bearer $IMAGINE_API_KEY" "$@") || answer=$'\n000'
  code=${answer##*$'\n'}
  body=${answer%$'\n'*}
}
# The status code with the API's own message, such as being out of credits.
explain() { echo "HTTP $code $(jq -r '.message // .error // empty' <<<"$body" 2>/dev/null || true)"; }

# Starts a generation and prints its id. Never sent twice: a lost answer may still be a paid job.
start() {
  local id
  request --max-time 60 "$API/$1/generate" -H "Content-Type: application/json" -d "$2"
  case $code in
    2??) ;;
    000) stop "No answer to the $1 request, so it may have started. Check your history before running this again." ;;
    *) stop "The $1 request was refused. $(explain)" ;;
  esac
  id=$(jq -er .data.id <<<"$body") || stop "The $1 request came back without a generation id: $body"
  echo "$1 generation: $id" >&2
  echo "$id"
}

# Checks until the generation is ready. A dropped connection, 429 or 5xx is not the end of the job.
wait_for() {
  local deadline=$((SECONDS + TIMEOUT))
  while :; do
    request --max-time 30 "$API/generations/$1/status"
    case $code in
      2??)
        case $(jq -r .data.status <<<"$body") in
          completed) echo "$body"; return ;;
          failed) stop "generation $1 failed" ;;
        esac ;;
      000 | 429 | 5??) echo "Check failed, trying again. $(explain)" >&2 ;;
      *) stop "Could not check generation $1. $(explain)" ;;
    esac
    ((SECONDS + INTERVAL <= deadline)) ||
      stop "Not ready after $TIMEOUT s, but it may still finish. Pick it up with: bash examples/curl.sh $1"
    sleep "$INTERVAL"
  done
}

if (($#)); then
  wait_for "$1" | jq -r '(.data.videos // .data.images)[0].url'
  exit
fi

id=$(start image "$(jq -n --arg p "$FRAME_PROMPT" '{model: "imagineart-2.0", input: {prompt: $p, aspect_ratio: "16:9"}}')")
frame=$(wait_for "$id" | jq -r '.data.images[0].url')
echo "start frame: $frame"

id=$(start video "$(jq -n --arg u "$frame" --arg p "$VIDEO_PROMPT" '{model: "minimax-h3-frames", input: {image_url: $u, prompt: $p, duration: 6, "resolution": "768P"}}')")
wait_for "$id" | jq -r '.data.videos[0].url'

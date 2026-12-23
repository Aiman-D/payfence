# Put PayFence online for free

This uses [Render](https://render.com), which reads `render.yaml` and sets up the app and its database together. It takes about 15 minutes, most of it waiting.

1. Push this project to a GitHub repository.
2. On Render, choose **New**, then **Blueprint**, and pick the repository.
3. Render asks for three values:

   | Name | What to enter |
   | --- | --- |
   | `STUDY_CODE` | Random letters for your tester link, such as `hjwtzcrk`. Only visits with this code count, so pick something nobody would guess. |
   | `GEMINI_API_KEY` | A free key from [Google AI Studio](https://aistudio.google.com/apikey). Leave it empty and the site uses the scripted agent and recordings. |
   | `VITE_REPOSITORY` | The address of your GitHub repository. The site links to it at the bottom of every page. |

4. Choose **Apply** and wait for the first build. The site's address looks like `https://payfence-abcd.onrender.com`.

## Check it

- `/api/health` says `"ok": true` and names the AI model, or `scripted` if there is no key.
- On the Attack it page, a run with the live AI finishes within a minute.
- `/results` shows no testers yet.

## Add a copy that opens at once

[`site.yml`](../.github/workflows/site.yml) also puts the website on GitHub Pages, which never sleeps. The ready-made orders work there straight away, from answers the real server gave when the copy was built. Everything else goes to the server on Render, and the page says so while it wakes up.

1. On GitHub, open **Settings**, then **Pages**, and set the source to **GitHub Actions**.
2. In `site.yml`, set `VITE_SERVER` to your address on Render. If your repository isn't called `payfence`, change `base` in `web/vite.config.js` too.
3. On Render, set `WEBSITES` to `https://<you>.github.io`, so that the server answers the copy.
4. Run the **Website** workflow from the Actions tab. The copy is at `https://<you>.github.io/payfence`.

## Invite testers

Send people `https://<you>.github.io/payfence/test?k=<STUDY_CODE>`. Testers have to be 18 or older, and the page asks them to confirm it. The link hides the rest of the site, so nobody sees what the test is about first.

A free server falls asleep after 15 minutes without visitors and takes about a minute to wake up, and the first visitor can even get an error page. The copy below doesn't have that problem.

## Save the answers

Free databases on Render are deleted after about a month. Before then, copy `ADMIN_KEY` from the service's Environment page and open `https://<your site>/api/study.csv?key=<ADMIN_KEY>`. The file has no names in it: a tester number, the screen, the order, the choice and the time it took.

## Limits to know about

- The live AI is Gemini 3.5 Flash-Lite, held to 2 runs a minute and 60 a day. A run takes about five requests, and in late 2026 people saw about 500 free requests a day for that model and only 20 for the bigger Flash models. Your own numbers are on the rate limit page in Google AI Studio. Change `LIVE_RUNS_PER_MINUTE` and `LIVE_RUNS_PER_DAY` if your key allows more. When the limit is used up, the site plays a recording or uses the scripted agent, and says so.
- Limits are counted in memory, so they reset when the app restarts, and they only work with one copy of the app running.

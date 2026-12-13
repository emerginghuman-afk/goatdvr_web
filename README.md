# goatdvr_web
Chaturbate DVR (no yt-dlp needed)

GoatDVR_Web is a python driven, browser interfaced tool for recording live Chaturbate video streams.  

Monitor and record multiple models at once.

<img width="702" height="958" alt="goatdvr_web" src="https://github.com/user-attachments/assets/40f07997-0cee-4e87-9b14-bfd0fed8dd7e" />

Does not use yt-dlp (currently not working for YouTube, Chaturbate, and a bunch of other sites).

Windows instructions.
Requirements:  Python installed.

Place the files (recorder.py and app.py) in a folder. Create and activate your development environment by opening up a PowerShell in the folder you placed the .py files and running the commands:

python -m venv .venv

.venv\Scripts\Activate.ps1

Once your environment is active, install the dependency packages by typing the following into PowerShell:

pip install fastapi

pip install uvicorn

pip install playwright

playwright install chromium

Run the app in PowerShell:

uvicorn app:app --host 127.0.0.1 --port 8765

Once the app is running, it will display a link to an IP address.  CTRL-click this link and it will open up the GoatDVR-Web application interface in a web browser tab.  

The first time the program loads, it will create 2 folders setting along with it:  cb_browser_profile, and recordings_web.  recordings_web is the folder you're video files will be saved in. cb_browser_profile is the folder that stores your Chrome session details and tokens for the program to access the models video playlists.  

Usage:

Load the program.  It will launch a browser so that you can log into Chaturbate.  Once you login, the browser will minimize to your task bar.  Don't close this browser or any of the tabs it opens - this is the source for the streams. 

Type in a model name ('stonedwanker' for example) and click the "Add" button.  A row will appear for that model.  Click the "Rec" button to start recording the stream.  The "minimized" browser will open briefly and load the models page into a new tab and then minimize to the taskbar again.  

If a model goes off line and the feed stops, GoatDVR_Web will monitor for them to come back online publicly and start recording again.  You can disable the auto-record monitoring by clicking the "Stop" button while recording.  Record monitoring is enabled when you click the "Rec" button again.  Recordings can be configured to be a certain length - 1 min, 5 min, 15 min, 30 min, 1 hour, and No Split.  No Split will not split the recording into time limited segments.  While recording, if a time limit is reached, the recording is stopped and a new recording is started.  Previously recorded streams will show up in a list box for you to click and watch.

When a recording stops, the models tab in the "minimized" browser is closed.  If the recording starts again, it will reopen.  This is a work in progress.  

I admit, this is not as smooth as my GoatDVR program, but it used yt-dlp and that isn't going to work anymore.  There are drawbacks to GoatDVR_Web.  First off, because Chaturbate doesn't allow anonymous viewing of cams anymore, you have to be logged in and age verified.  Secondly, Chaturbate has hidden it's playlist so the video stream is not detectable unless you have a models room open.

This is where it gets a bit ugly.  You're logged in nickname will be parked in the models room that you are recording.  You won't be an anonymous view with this.  Hopefully yt-dlp will give us a workaround and we can go back to the original GoatDVR (https://grsplace.com).  

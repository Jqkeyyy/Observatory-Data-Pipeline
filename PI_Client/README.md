This script is ran via systemd. By doing this the script client.py will run automatically if the Pi reboots.

Here are the steps I used to configure the script:

### 0. Copy the files and install what it needs:

Copy `client.py` and the `scripts/` folder to `/home/pi/observatory/`, then:

```
pip install requests pillow
```


### 1. Create the service file:

```
sudo nano /etc/systemd/system/observatory-client.service
```


### 2. Add the configuration:

```
[Unit]
Description=Observatory Pi Camera Client Service
After=network.target

[Service]
ExecStart=/usr/bin/python3 /home/pi/observatory/client.py
Environment=OBSERVATORY_SERVER=http://<server ip>:5000
Environment=PI_API_KEY=<same PI_API_KEY as the server's backend/.env>
Restart=always
User=pi

[Install]
WantedBy=multi-user.target
```

### 3. Enable and start the service:

```
sudo systemctl enable observatory-client.service
sudo systemctl start observatory-client.service
```


### 4. Verify the service is running:

I would run the once to verify the service is running then once again after a restart.

```
sudo systemctl status observatory-client.service
```


### If an upload fails

After a job, the Pi tries the upload 3 times, 2 minutes apart. If it still can't (network down, server off),
it keeps the pictures in `/home/pi/observatory_staging/failed_uploads/job_<id>/` and tries again about once an hour
while it's idle. They're deleted from the Pi only after the server has them.

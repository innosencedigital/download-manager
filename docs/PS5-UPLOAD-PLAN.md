# Plan: send files to a PS5 over FTP

Status: to be built later, in this repository. Step 1 is written (`tools/ps5_speed_test.py`) and waiting for a result from the real console. That result decides whether the rest is worth building.

## What to expect

- **Many small files:** perhaps 2 to 5 times faster than FileZilla's defaults, but little better than FileZilla set to 10 transfers. This is an estimate, not a measurement.
- **One large file:** little or no gain once the network or the console's drive is the limit.
- **Console limits:** the authors of zftpd, one PS5 FTP server, report wired uploads to the internal drive of about 20 MB/s on firmware 4.03, 50 on 8.60, 85 on 9.00 and 113 on 10.00. Source: https://github.com/seregonwar/zftpd/wiki

## Try in FileZilla first

1. Settings, Transfers: set Maximum simultaneous transfers to 10, and check that Limit for concurrent uploads isn't lower.
2. Site Manager, Transfer Settings: check that the number of connections isn't limited.
3. Set the transfer type to Binary.
4. Use a network cable for both the Mac and the PS5, and pause downloads on the console.

## Design

- A Send to PS5 tab in Download Manager, with the transfer code in a new `haul/upload.py`. The queue, history, retry timing, speed display and parts view can be reused. The HTTP code can't.
- Send several files at once: start with 4 and adjust to the measured speed.
- Keep connections open between files, create folders first, and mix large and small files.
- Resume with SIZE, REST and STOR, sending the last few megabytes again for safety.
- Compare sizes after every file. Offer a full read-back check, which roughly doubles the time.
- **Splitting one file stays off by default.** The source code of ftpsrv, another PS5 server, cuts the file at the end of each finished part, so parallel parts could silently damage it. zftpd's code looks safe, but this is untested. Turn it on only for a server that passes a test: upload a small file in parts that finish out of order, read it back and compare. Source: https://github.com/ps5-payload-dev/ftpsrv (`src/cmd.c`)

## Build order

1. Speed test script: one large file, then several files over 2, 4 and 8 connections, then 500 small files. It deletes only the files it made.
2. Compare with FileZilla at 10 transfers. Stop here if the gain is under about 20%.
3. Uploader with resume, tested against a fake FTP server.
4. The tab in Download Manager.
5. Splitting, only where the check passes.

## The setup

- Version given as 14.42 (not yet known whether that is the console's firmware or the FTP server)
- Wi-Fi
- FileZilla: 10 connections, about 12 MB/s in total
- A mix of large files and many small ones
- Destination: the internal drive

12 MB/s is about the most a 100 Mbit/s link can carry, so the network may be the limit. If the speed test shows one connection doing as well as ten, a new uploader won't help with large files, and a network cable will.

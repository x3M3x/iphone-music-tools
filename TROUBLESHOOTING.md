# Troubleshooting

## Phone is not listed

Use a data cable, unlock the iPhone and tap **Trust**. The Apple Mobile Device Service (from iTunes or Apple Devices) must be running. The list refreshes every few seconds.

## Import stopped or connection terminated

Keep the phone unlocked and connected and press **Import** again. Interrupted songs are marked done if they reached the phone and sent again if not; playlists are rebuilt from the live phone. Do not delete the history file. If a recovered song fails verification, delete that song on the phone and import it again.

## A song is missing or does not play

Check the skipped-files message and `%LOCALAPPDATA%\iPhoneMusic\app.log`. Protected (.m4p) files are not supported.

## Wrong order

The order comes from each file's creation date. Copying a file can give it a new creation date; the File date column shows what will be used.

## Privacy

Music, reports, history databases, device databases, pairing records and logs are personal. Keep them out of commits and public issues.

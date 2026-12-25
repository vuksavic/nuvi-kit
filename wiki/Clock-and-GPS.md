# Clock and GPS

## The year 2007 bug

GPS satellites send the week number modulo 1024. A receiver has to know which 1024-week period it is in. This
firmware assumes 1999 to 2019, so since April 2019 every date is 1024 weeks too early.

- Our unit showed 2007 in December 2026, 1029 weeks behind, with the right time of day.
  The five extra weeks are probably time the clock stood still with an empty battery (guess).
- The wrong date also breaks summer time: the screen showed 19:02 when it was 18:02.
- Position and navigation still work.
- `0x100d5a0c` takes the time of the first fix after each start and writes it to the clock chip (`bl 0x100ea30a` at
  `0x100d5a40`).

**Set the clock from the PC:** `nuvitool.py --clock set`. It sends UTC. Confirmed. The next GPS fix after a restart
puts the wrong year back on stock firmware.

**Fix in the patch `touch`:** dates before 2020 get 1024 weeks added before they reach the clock chip, and later dates
stay as they are. That is right until November 2038. In the emulator it passed with dates in 2019, 2026 and 2038. We are
still waiting for a real GPS fix.

**Wrong date without a fix:** at every start the firmware also copies the time of the GPS module to the clock, fix or not
(call at `0x100d408e`, from the code). On our unit the module once gave 00:00 at the start of GPS week 397, which is
2007-04-01 in stock and 2026-11-15 with the year fix. We do not know if that is a default or an old stored week.
`--clock set` corrects the clock until the next start. A real fix should correct the module too (not yet seen).

**Fix in the patch `clock`:** the first message sets the clock only with a fix (type 3 or higher, the limit stock uses for
all later messages). Without one the clock chip keeps running from the last right time. The startup waits up to 4 seconds
for the flag at `0x109300f2` (`0x100d3a64`), so the patch sets it in both cases. On our unit the clock stayed right over one
restart without a fix, but the module had the right time in that run, so the case that the patch is for is only emulated.

The patch also ignores a right time without a fix. After the flash of `display` the clock was 853 seconds behind while the
module had the right time. `--clock set` corrected it.

Open: after an earlier flash the clock was 632 seconds ahead, at normal speed. It had been right before. We do not know why.

## Clock format

Packet `0x0e`, UTC: u8 month, u8 day, u16 year, u16 hour, u8 minute, u8 second. Command `0x05` reads it, sending the packet
sets it. Inside, time is seconds since 1989-12-31.

## Live position

`nuvitool.py --gps` starts Garmin's position records (command `0x31`, stop `0x32`). One comes per second as
packet `0x33`, in Garmin's D800 format: fix type, latitude and longitude in radians, height, speed, time. The nüvi does this
although its protocol list does not mention it.

So the nüvi can work as a USB GPS receiver with no patch, once the live link is up. We have seen the records only
without a fix, so the values while moving are not checked. Position records are private. Do not paste them into
bug reports.

Our first plan was to write this ourselves, because the firmware's texts contain no protocol names. The code turned out to
be there already.

If the live link is not an option, the GPS chip's serial line inside the case is another way (guess, never opened).

## GPS simulator

System settings has a GPS Simulator switch. Whether a PC can feed positions is an [open question](Open-questions.md).

## Wrong time after a power-off

Every time the clock is set, the firmware also saves that time as setting `0x1012`. At startup `0x100ea32e` compares the clock
chip with it. The saved time goes into the chip when the chip is unreadable, shows an earlier time, or is more than 9 years ahead.

On our unit the chip loses its time when the nüvi is fully off. The clock then goes on from the last saved time, so it is behind
by the time since the last setting. Two starts in a row did this, and the saved value read from memory matched to the second. A
restart without a power-off keeps the right time.

The GPS module kept the right time through the same power-offs, also without a fix. The patch `clock` ignores it until there is a
fix, so with that patch the clock stays wrong indoors. `nuvitool.py --clock set` corrects it until the next power-off.

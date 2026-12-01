# frames.csv – source and licence

`frames.csv` holds the 16 clean FUNCUBE-1 frames of SatNOGS observation 14932721 (station 2107), copied
row for row from `data/tables/frames.csv` (same columns). It lets `bench/link_signed.load_frames` work on a
fresh clone, where `data/tables/` (git-ignored, rebuilt by the pipeline) does not exist.

Source data: SatNOGS Network (https://network.satnogs.org/), observation 14932721, © the SatNOGS
project (Libre Space Foundation) and the station operator, distributed under CC BY-SA 4.0
(https://creativecommons.org/licenses/by-sa/4.0/). This derived table is shared under the same licence.
See `data/DATA.md` section 7.

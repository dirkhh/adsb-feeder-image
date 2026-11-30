Changes since v3.0.15
=======
- aggregators: add PlaneLookout
- aggregators: add Planescope
- relax user name handling for OpenSky
- attempt to improve the AirNav status situation
- update container versions
- aggregators: ShipXplorer can now register the station with a sharing key and serial number
- sync README.md with data.py to ensure all aggregators are listed
- aggregators: add UlsterRadar
- acars: add AvioADSB as ACARS / VDL2 / HFDL aggregator
- aggregators: AvioADSB now takes MLAT data
- aggregators: add planedata.io
- aggregators: add TailNav
- aggregators: add Metar Atlas
- aggregators: fix PlaneTrack status link

> [!NOTE]
> Based on the available usage information, I have significantly reduced the number of images provided here. If there's one that you need for a different SBC which is supported either by Armbian or DietPi, please post a request on the [Zulip server](https://adsblol.zulipchat.com/#narrow/stream/391168-adsb-feeder-image)

> [!WARNING]
> Images can take more than 5 minutes before the web interface is available. Please be patient.

> [!NOTE]
> Currently the default LePotato images does NOT support WiFi. For the other images, we recommend against configuring WiFi with the Pi Imager when you write the image to SD-card. Instead use the automatic hotspot to set up WiFi: if there is no network connection detected, all WiFi enabled images will create a hotspot named `adsb.im-feeder`. You can then connect to that hotspot and set up SSID/password of the access point you want the feeder to connect to.

For Raspberry Pis there are multiple images available. For most users the Raspbian based `adsb-im-raspberrypi64-pi-2-3-4-5-v....img.xz` is likely the best choice, but there are also two DietPi based images available for those who prefer that.




Changes since v3.0.16
=======
- UI: complete redesign
- UI: better notification when SDRs don't match the enabled protocols
- UI: show the enabled non-ADS-B aggregators (if any) on the feeder homepage
- UI: separate AIS aggregators into account-based and account-less
- update (almost) all the containers
- aggregators: add Squawk
- aggregators: add FRL Radar
- aggregators: add Koluje
- aggregators: add Crosswind
- aggregators: add OpenFlight
- Stage 2: remote settings imports from upgraded micro feeders require a one-time code from System Management or SSH. Upgrade Stage 2 first.
- aggregators: fix AirNav Radar status
- aggregators: AvioADSB now takes MLAT data
- persist RV station ID and UUID (that could get lost earlier, potentially leading to stranded feeders)
- ACARS: add ADSBItalia as ACARS / VDL2 / HFDL aggregator
- ACARS: add Squawk as ACARS / VDL2 aggregator
- ACARS: add AvioADSB as ACARS / VDL2 / HFDL aggregator
- AIS: add Gangway AIS
- AIS: add Pelyr
- AIS: add AIS Trail
- AIS: add ADSB-Network (RadarVirtuel)
- AIS: add ADSBItalia
- AIS: add APRS.fi
- AIS: add AisVesselTracker (Voyage Radar)
- AIS: add MastChain
- AIS: add ArkSignal
- AIS: add Skydex
- AIS: add VesselTracker
- AIS: add Telltale
- AIS: add SanNetwork
- AIS: add mlat.uk
- AIS: add Open Waters
- AIS: add AIS Commons
- AIS: add UlsterRadar
- AIS: support IP:port format for pocketmariner

> [!NOTE]
> Based on the available usage information, I have significantly reduced the number of images provided here. If there's one that you need for a different SBC which is supported either by Armbian or DietPi, please post a request on the [Zulip server](https://adsblol.zulipchat.com/#narrow/stream/391168-adsb-feeder-image)

> [!WARNING]
> Images can take more than 5 minutes before the web interface is available. Please be patient.

> [!NOTE]
> Currently the default LePotato images does NOT support WiFi. For the other images, we recommend against configuring WiFi with the Pi Imager when you write the image to SD-card. Instead use the automatic hotspot to set up WiFi: if there is no network connection detected, all WiFi enabled images will create a hotspot named `adsb.im-feeder`. You can then connect to that hotspot and set up SSID/password of the access point you want the feeder to connect to.

For Raspberry Pis there are multiple images available. For most users the Raspbian based `adsb-im-raspberrypi64-pi-2-3-4-5-v....img.xz` is likely the best choice, but there are also two DietPi based images available for those who prefer that.




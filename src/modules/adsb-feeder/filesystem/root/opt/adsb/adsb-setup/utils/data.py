# dataclass
import csv
import os
import traceback
from dataclasses import dataclass, field
from typing import Any, ClassVar, Optional, Union

from utils.config import read_values_from_env_file

from .environment import Env
from .netconfig import NetConfig
from .paths import (
    ADSB_BASE_DIR,
    ADSB_CONFIG_DIR,
    DOCKER_IMAGE_VERSIONS_FILE,
    ENV_FILE,
    FEEDER_IMAGE_NAME_FILE,
    HOTSPOT_DISABLED_FILE,
    SECURE_IMAGE_FILE,
    VERSION_FILE,
)
from .util import is_true, print_err, stack_info


@dataclass
class Data:
    """Singleton dataclass for application configuration and state."""

    instance: ClassVar["Data"]

    def __new__(cls) -> "Data":
        if not hasattr(cls, "instance"):
            cls.instance = super(Data, cls).__new__(cls)
        return cls.instance

    @classmethod
    def reset_for_testing(cls) -> None:
        """
        Reset singleton state for testing. DO NOT USE IN PRODUCTION.

        This method clears the singleton instance and any cached state,
        and forces all Env objects to re-read from config.json.
        This allows tests to start with a fresh Data instance using
        updated config files.

        Raises:
            RuntimeError: If called outside of test environment
        """
        if not os.environ.get("ADSB_TEST_ENV"):
            raise RuntimeError("reset_for_testing() can only be called in test environment (ADSB_TEST_ENV must be set)")

        # Delete the singleton instance if it exists
        if hasattr(cls, "instance"):
            # Clear the _env_by_tags_dict cache if instance exists
            if hasattr(cls.instance, "_env_by_tags_dict"):
                cls.instance._env_by_tags_dict.clear()
            delattr(cls, "instance")

        # Force all Env objects to re-read from config file
        # This allows tests to provide new config.json files
        if hasattr(cls, "_env"):
            for env_obj in cls._env:
                if hasattr(env_obj, "_reconcile"):
                    env_obj._reconcile(value=None, pull=True)

    data_path = ADSB_BASE_DIR
    config_path = ADSB_CONFIG_DIR
    env_file_path = ENV_FILE
    version_file = VERSION_FILE
    secure_image_path = SECURE_IMAGE_FILE
    hotspot_disabled_path = HOTSPOT_DISABLED_FILE
    is_feeder_image = True
    _env_by_tags_dict: dict[tuple[str, ...], Env] = field(default_factory=dict[tuple[str, ...], Env])
    _env_file_vals: dict[str, Union[str, int]] = field(default_factory=dict)

    ultrafeeder: list = field(default_factory=list)
    previous_version = ""
    adsbim_api_url = "https://adsb.im/api"

    _proxy_routes = [
        # endpoint, port, url_path
        ["/map/", "TAR1090", "/"],
        ["/tar1090/", "TAR1090", "/"],
        ["/graphs1090/", "TAR1090", "/graphs1090/"],
        ["/graphs/", "TAR1090", "/graphs1090/"],
        ["/stats/", "TAR1090", "/graphs1090/"],
        ["/skystats/", "SKYSTATS", "/"],
        ["/fa/", "PIAWAREMAP", "/"],
        ["/fa-status/", "PIAWARESTAT", "/"],
        ["/fa-status.json/", "PIAWARESTAT", "/status.json"],
        ["/fr24/", "FLIGHTRADAR", "/"],
        ["/fr24-monitor.json/", "FLIGHTRADAR", "/monitor.json"],
        ["/planefinder/", "PLANEFINDER", "/"],
        ["/planefinder-stat/", "PLANEFINDER", "/stats.html"],
        ["/dump978/", "UAT978", "/skyaware978/"],
        ["/logs/", "DAZZLE", "/"],
        ["/dozzle/<sub_path>", "DAZZLE", "/"],
        ["/config/", "DAZZLE", "/setup"],
        ["/acarshub/", "ACARSHUB", "/"],
        ["/aiscatcher/", "AISCATCHER", "/"],
        ["/radiosonde/", "RADIOSONDE", "/"],
    ]

    @property
    def proxy_routes(self) -> list[list[Union[str, int]]]:
        ret = []
        for [endpoint, _env, path] in self._proxy_routes:
            env_name = "AF_" + _env.upper() + "_PORT"
            env = self.env(env_name)
            if env is None:
                print_err(f"env {env_name} is not a known Env variable")
                continue
            port = env.value
            ret.append([endpoint, port, path])
            if endpoint in [
                "/fr24/",
                "/fr24-monitor.json/",
                "/fa/",
                "/fa-status/",
                "/fa-status.json/",
                "/planefinder/",
                "/planefinder-stat/",
            ]:
                # inc_port is the id of the stage2 microfeeder
                # example endpoint: '/fa-status.json_<int:inc_port>/'
                # this is passed to the URL handling function in flask.py
                # this function will add (inc_port * 1000) to the port
                if endpoint[-1] == "/":
                    ret.append([endpoint[:-1] + f"_<int:inc_port>/", port, path])
                else:
                    ret.append([endpoint + f"_<int:inc_port>", port, path])
            if endpoint in [
                "/map/",
                "/stats/",
            ]:
                # idx is the id of the stage2 microfeeder
                # example endpoint: '/map_<int:idx>/'
                # this is passed to the URL handling function in flask.py
                # this function will insert /idx into the URL after the domain
                if endpoint[-1] == "/":
                    ret.append([endpoint[:-1] + f"_<int:idx>/", port, path])
                else:
                    ret.append([endpoint + f"_<int:idx>", port, path])
        return ret

    # this is the ONE place where all details about ultrafeeder aggregators should go
    netconfigs_list = [
        NetConfig(
            identifier="adsblol",
            name="adsb.lol",
            website="https://adsb.lol/",
            links=["https://api.adsb.lol/0/me"],
            ordinal=0,
            adsb_config="adsb,feed.adsb.lol,30004,beast_reduce_plus_out",
            mlat_config="mlat,feed.adsb.lol,31090",
            policy="https://adsb.lol/privacy-license/",
        ),
        NetConfig(
            identifier="adsbfi",
            name="adsb.fi",
            website="https://globe.adsb.fi/",
            links=["https://api.adsb.fi/v1/myip"],
            ordinal=10,
            adsb_config="adsb,feed.adsb.fi,30004,beast_reduce_plus_out",
            mlat_config="mlat,feed.adsb.fi,31090",
            policy="https://adsb.fi/privacy",
        ),
        NetConfig(
            identifier="alive",
            name="airplanes.live",
            website="https://globe.airplanes.live/",
            links=["https://airplanes.live/myfeed/"],
            ordinal=20,
            adsb_config="adsb,feed.airplanes.live,30004,beast_reduce_plus_out",
            mlat_config="mlat,feed.airplanes.live,31090",
            policy="https://airplanes.live/privacy-policy/",
        ),
        NetConfig(
            identifier="adsbx",
            name="ADSBExchange",
            website="https://globe.adsbexchange.com/",
            links=["https://www.adsbexchange.com/myip/"],
            ordinal=30,
            adsb_config="adsb,feed1.adsbexchange.com,30004,beast_reduce_plus_out",
            mlat_config="mlat,feed.adsbexchange.com,31090",
            policy="https://www.adsbexchange.com/privacy-policy/",
        ),
        NetConfig(
            identifier="tat",
            name="TheAirTraffic",
            website="https://globe.theairtraffic.com/",
            links=["https://theairtraffic.com/myip/"],
            ordinal=73,
            adsb_config="adsb,feed.theairtraffic.com,30004,beast_reduce_plus_out",
            mlat_config="mlat,feed.theairtraffic.com,31090",
            policy="https://theairtraffic.com/privacy/",
        ),
        NetConfig(
            identifier="flyitaly",
            name="Fly Italy ADSB",
            website="https://mappa.flyitalyadsb.com/",
            links=["https://my.flyitalyadsb.com/am_i_feeding"],
            ordinal=75,
            adsb_config="adsb,dati.flyitalyadsb.com,4905,beast_reduce_plus_out",
            mlat_config="mlat,dati.flyitalyadsb.com,30100",
            policy="https://flyitalyadsb.com/informazioni-legali-e-privacy/",
        ),
        NetConfig(
            identifier="planespotters",
            name="Planespotters",
            website="https://radar.planespotters.net/",
            links=["https://www.planespotters.net/feed/status"],
            ordinal=77,
            adsb_config="adsb,feed.planespotters.net,30004,beast_reduce_plus_out",
            mlat_config="mlat,mlat.planespotters.net,31090",
            policy="https://www.planespotters.net/legal/privacypolicy/",
        ),
        NetConfig(
            identifier="dataero",
            name="Dataero",
            website="https://dataero.eu/",
            links=[""],
            ordinal=80,
            adsb_config="adsb,adsb.dataero.eu,30005,beast_reduce_plus_out",
            mlat_config="mlat,adsb.dataero.eu,31090",
            policy="https://dataero.eu/privacy-policy",
        ),
        NetConfig(
            identifier="adsbiq",
            name="ADSBiq",
            website="https://adsbiq.com/",
            links=[""],
            ordinal=84,
            adsb_config="adsb,feed.adsbiq.com,30004,beast_reduce_plus_out",
            mlat_config="mlat,feed.adsbiq.com,31090",
            policy="https://adsbiq.com/privacy",
        ),
        NetConfig(
            identifier="flyoverhead",
            name="FlyOverhead",
            website="https://flyoverhead.com/",
            links=[""],
            ordinal=85,
            adsb_config="adsb,feed.flyoverhead.com,30004,beast_reduce_plus_out",
            mlat_config="",
            policy="https://flyoverhead.com/legal/privacy",
        ),
        NetConfig(
            identifier="flyrealtraffic",
            name="RealTraffic",
            website="https://flyrealtraffic.com/",
            links=[""],
            ordinal=88,
            adsb_config="adsb,feed.flyrealtraffic.com,30004,beast_reduce_plus_out",
            mlat_config="",
            policy="",
        ),
        NetConfig(
            identifier="flightdeck",
            name="FlightDeck",
            website="https://www.tryflightdeck.com/",
            links=[""],
            ordinal=89,
            adsb_config="adsb,feed.tryflightdeck.com,30004,beast_reduce_plus_out",
            mlat_config="",
            policy="https://www.tryflightdeck.com/feeder-privacy",
        ),
        NetConfig(
            identifier="hpradar",
            name="HPRadar",
            website="https://skylink.hpradar.com/",
            links=[""],
            ordinal=90,
            adsb_config="adsb,skyfeed.hpradar.com,30004,beast_reduce_plus_out",
            mlat_config="mlat,skyfeed.hpradar.com,31090",
            policy="",
        ),
        NetConfig(
            identifier="avdelphi",
            name="AVDelphi",
            website="https://www.avdelphi.com/coverage.html",
            links=[""],
            ordinal=100,
            adsb_config="adsb,data.avdelphi.com,24999,beast_reduce_plus_out",
            mlat_config="",
            policy="https://www.avdelphi.com/privacy.html",
        ),
        NetConfig(
            identifier="adsbitalia",
            name="ADSB Italia",
            website="https://www.adsbitalia.it/",
            links=["https://adsbitalia.it/status.html"],
            ordinal=172,
            adsb_config="adsb,adsbitalia.it,31108,beast_reduce_plus_out",
            mlat_config="mlat,mlat.adsbitalia.it,41113",
            policy="https://www.adsbitalia.it/privacy-policy.html",
        ),
        NetConfig(
            identifier="map.flights",
            name="map.flights",
            website="https://map.flights",
            links=["https://map.flights/myfeed"],
            ordinal=173,
            adsb_config="adsb,feed.map.flights,30004,beast_reduce_plus_out",
            mlat_config="mlat,mlat.map.flights,31090",
            policy="https://map.flights/privacy",
        ),
        NetConfig(
            identifier="adsbwin",
            name="adsb.win",
            website="https://adsb.win/",
            links=["https://adsb.win/my-feeder"],
            ordinal=187,
            adsb_config="adsb,feed.adsb.win,30004,beast_reduce_plus_out",
            mlat_config="mlat,mlat.adsb.win,31090",
            policy="https://adsb.win/privacy-license",
        ),
        NetConfig(
            identifier="planetrack",
            name="PlaneTrack",
            website="https://planetrack.ai/",
            links=["https://planetrack.ai/myip?uuid=<ULTRAFEEDER_PLANETRACK_UUID>"],
            ordinal=196,
            adsb_config="adsb,feed.planetrack.ai,30004,beast_reduce_plus_out",
            mlat_config="mlat,feed.planetrack.ai,31090",
            policy="https://planetrack.ai/privacy.html",
        ),
        NetConfig(
            identifier="skydex",
            name="Skydex",
            website="https://feed.skydex.online/",
            links=["https://skydex.online/feed"],
            ordinal=203,
            adsb_config="adsb,feed.skydex.online,30004,beast_reduce_plus_out",
            mlat_config="",
            policy="https://feed.skydex.online/privacy.html",
        ),
        NetConfig(
            identifier="avioadsb",
            name="AvioADSB",
            website="https://avioadsb.org/live/",
            links=["https://avioadsb.org/api/feed/status"],
            ordinal=210,
            adsb_config="adsb,feed.avioadsb.org,30004,beast_reduce_plus_out",
            mlat_config="mlat,feed.avioadsb.org,31004",
            policy="https://avioadsb.org/data-policy",
        ),
        NetConfig(
            identifier="mlatuk",
            name="mlat.uk",
            website="https://mlat.uk",
            links=[""],
            ordinal=211,
            adsb_config="adsb,feed.mlat.uk,30004,beast_reduce_plus_out",
            mlat_config="mlat,feed.mlat.uk,31090",
            policy="https://www.mlat.uk/privacy",
        ),
        NetConfig(
            identifier="ulsterradar",
            name="UlsterRadar",
            website="https://ulsterradar.com/",
            links=["https://ulsterradar.com/my-feeder.php"],
            ordinal=212,
            adsb_config="adsb,feed.ulsterradar.com,30004,beast_reduce_plus_out",
            mlat_config="mlat,mlat.ulsterradar.com,31092",
            policy="https://ulsterradar.com/feed-policy.php",
        ),
        NetConfig(
            identifier="planedata",
            name="planedata.io",
            website="https://planedata.io/",
            links=["https://planedata.io/contribute"],
            ordinal=213,
            adsb_config="adsb,feed.planedata.io,30004,beast_reduce_plus_out",
            mlat_config="mlat,feed.planedata.io,31090",
            policy="https://planedata.io/privacy",
        ),
        NetConfig(
            identifier="tailnav",
            name="TailNav",
            website="https://tailnav.com/",
            links=["https://tailnav.com/feed/check"],
            ordinal=220,
            adsb_config="adsb,feed.tailnav.com,30004,beast_reduce_plus_out",
            mlat_config="",
            policy="https://tailnav.com/privacy",
        ),
        NetConfig(
            identifier="metaratlas",
            name="Metar Atlas",
            website="https://metaratlas.com/",
            links=["https://metaratlas.com/feed/status"],
            ordinal=221,
            adsb_config="adsb,feed.metaratlas.com,30004,beast_reduce_plus_out",
            mlat_config="",
            policy="https://metaratlas.com/feed/privacy",
        ),
        NetConfig(
            identifier="planescope",
            name="Planescope",
            website="https://planescope.app/",
            links=["https://planescope.app/feed"],
            ordinal=222,
            adsb_config="adsb,feed.planescope.app,30004,beast_reduce_plus_out",
            mlat_config="mlat,feed.planescope.app,31090",
            policy="https://planescope.app/legal/privacy#feeders",
        ),
        NetConfig(
            identifier="planelookout",
            name="PlaneLookout",
            website="https://planelookout.com/",
            links=["https://planelookout.com/feed"],
            ordinal=223,
            adsb_config="adsb,feed.planelookout.com,30004,beast_reduce_plus_out",
            mlat_config="mlat,feed.planelookout.com,31090",
            policy="",
        ),
        NetConfig(
            identifier="frlradar",
            name="FRL Radar",
            website="https://frlradar.nl/",
            links=["https://frlradar.nl/mlat/"],
            ordinal=224,
            adsb_config="adsb,feed.frlradar.nl,30004,beast_reduce_plus_out",
            mlat_config="mlat,feed.frlradar.nl,30100",
            policy="https://frlradar.nl/privacy/",
        ),
        NetConfig(
            identifier="koluje",
            name="Kołuje",
            website="https://koluje.pl/",
            links=["https://adsb.koluje.pl/status"],
            ordinal=224,
            adsb_config="adsb,feed.koluje.pl,30004,beast_reduce_plus_out",
            mlat_config="",
            policy="https://adsb.koluje.pl/prywatnosc.html",
        ),
        NetConfig(
            identifier="squawk",
            name="Squawk",
            website="https://getsquawk.app/",
            links=[""],
            ordinal=230,
            adsb_config="adsb,feed.getsquawk.app,30004,beast_reduce_plus_out",
            mlat_config="",
            policy="https://getsquawk.app/privacy",
        ),
        NetConfig(
            identifier="crosswind",
            name="Crosswind",
            website="https://crosswind.one/",
            links=["https://crosswind.one/feed#<ULTRAFEEDER_CROSSWIND_UUID>"],
            ordinal=240,
            adsb_config="adsb,feed.crosswind.one,30004,beast_reduce_plus_out",
            mlat_config="",
            policy="https://crosswind.one/privacy",
        ),
        NetConfig(
            identifier="openflight",
            name="OpenFlight",
            website="https://feed.openflight.klyrone.com/",
            links=["https://feed.openflight.klyrone.com/status#<ULTRAFEEDER_OPENFLIGHT_UUID>"],
            ordinal=250,
            adsb_config="adsb,feed.openflight.klyrone.com,30004,beast_reduce_plus_out",
            mlat_config="",
            policy="https://feed.openflight.klyrone.com/privacy",
        ),
    ]

    # load custom aggregators from csv file
    # name;adsb_config;mlat_config;webURL;statusURL;privacyURL
    custom_aggs_filename = "/opt/adsb/config/custom_aggregators.csv"
    custom_aggs_ordinal = 1021
    try:
        with open(custom_aggs_filename, "r") as file:
            clean_lines = (line for line in file if not line.lstrip().startswith("#"))
            reader = csv.reader(clean_lines, delimiter=";")
            for row in reader:
                print_err(f"parsing: {row}")
                # Extend the list with ""
                row += [""] * (8 - len(row))
                no_space_name = "".join(row[0].split())
                netconfig = NetConfig(
                    identifier=no_space_name,
                    name=row[0],
                    website=row[3],
                    links=[row[4]],
                    ordinal=custom_aggs_ordinal,
                    adsb_config=row[1],
                    mlat_config=row[2],
                    policy=row[5],
                )
                netconfigs_list.append(netconfig)
                custom_aggs_ordinal = custom_aggs_ordinal + 1

    except FileNotFoundError:
        pass
    except Exception:
        # Unexpected errors should always be logged
        print_err(f"Error loading {custom_aggs_filename}")
        print_err(traceback.format_exc())

    # create dictionary from list
    netconfigs = {entry.identifier: entry for entry in netconfigs_list}

    # we have four different types of "feeders":
    # 1. integrated feeders (single SBC where one Ultrafeeder collects from SDR and send to aggregator)
    # 2. micro feeders (SBC with SDR(s) attached, talking to a stage2 micro proxy)
    # 3. stage2 micro proxies (run on the stage2 system, each talking to a micro feeder and to aggregators)
    # 4. stage2 aggregator (showing a combined map of the micro feeders)
    # most feeder related values are lists with element 0 being used either for an
    # integrated feeder, a micro feeder, or the aggregator in a stage2 setup, and
    # elements 1 .. num_micro_sites are used for the micro-proxy instances
    _env = {
        # Mandatory site data
        Env("FEEDER_LAT", default=[""], is_mandatory=True, tags=["lat"]),
        Env("FEEDER_LONG", default=[""], is_mandatory=True, tags=["lon"]),
        Env("FEEDER_ALT_M", default=[""], is_mandatory=True, tags=["alt"]),
        Env("FEEDER_TZ", default=[""], tags=["tz"]),
        Env("FEEDER_CLOSEST_AIRPORT", default=[""], tags=["closest_airport"]),
        Env("_ADSB_IM_INITIALS", default=["CHANGEME"], tags=["initials"]),
        Env("MLAT_SITE_NAME", default=[""], is_mandatory=True, tags=["site_name"]),
        Env("MLAT_SITE_NAME_SANITIZED", default=[""], is_mandatory=True, tags=["site_name_sanitized"]),
        Env("MLAT_NAME_OVERRIDE", default=[""], tags=["mlat_name_override"]),
        # global name
        Env("_ADSBIM_FQDN", default="", tags=["fqdn"]),
        Env("_ADSBIM_FQDN_IP", default="", tags=["fqdn_ip"]),
        Env("_ADSBIM_FQDN_EXT_IP", default="", tags=["fqdn_ext_ip"]),
        Env("_ADSBIM_FQDN_USED_SITE_NAME", default="", tags=["fqdn_used_site_name"]),
        Env("_ADSBIM_FQDN_CERT_STATE", default="", tags=["fqdn_cert_state"]),
        # what type of feeder are we looking at?
        Env("_ADSBIM_IS_ADSB_FEEDER", default=False, tags=["is_adsb_feeder", "is_enabled"]),
        Env("_ADSBIM_IS_ACARS_FEEDER", default=False, tags=["is_acars_feeder", "is_enabled"]),
        Env("_ADSBIM_IS_HFDL_FEEDER", default=False, tags=["is_hfdl_feeder", "is_enabled"]),
        # SDR settings are only valid on an integrated feeder or a micro feeder, not on stage2
        # sdrs_locked means the initial setup has been completed, don't change
        # SDR assignments unless requested explicitely by the user
        Env("FEEDER_SDRS_LOCKED", default=False, tags=["sdrs_locked"]),
        # misnomer, FEEDER_RTL_SDR is used as follows: READSB_DEVICE_TYPE=${FEEDER_RTL_SDR}
        Env("FEEDER_RTL_SDR", default="rtlsdr", tags=["readsb_device_type"]),
        Env("FEEDER_READSB_DEVICE", default="", tags=["readsb_device"]),
        Env(
            "FEEDER_ENABLE_BIASTEE",
            default=False,
            tags=["1090biastee", "is_enabled", "false_is_empty"],
        ),
        Env(
            "FEEDER_ENABLE_BIASTEE_2",
            default=False,
            tags=["1090_2biastee", "is_enabled", "false_is_empty"],
        ),
        Env(
            "FEEDER_ENABLE_UATBIASTEE",
            default=False,
            tags=["978biastee", "is_enabled", "false_is_empty"],
        ),
        Env("FEEDER_READSB_GAIN", default="autogain", tags=["1090gain"]),
        Env("FEEDER_READSB_GAIN_2", default="auto", tags=["1090_2gain"]),
        Env("FEEDER_AIRSPY_GAIN", default="auto", tags=["gain_airspy"]),
        Env("UAT_SDR_GAIN", default="autogain", tags=["978gain"]),
        Env("FEEDER_SERIAL_1090", tags=["1090serial"]),
        Env("FEEDER_SERIAL_1090_2", tags=["1090_2serial"]),
        Env("FEEDER_SERIAL_978", tags=["978serial"]),
        Env("FEEDER_UAT_DEVICE_TYPE", default="rtlsdr", tags=["uat_device_type"]),
        Env("READSB_NET_BR_OPTIMIZE_FOR_MLAT", tags=["beast-reduce-optimize-for-mlat"]),
        Env("FEEDER_MAX_RANGE", default=[300], tags=["max_range"]),
        Env("FEEDER_USE_GPSD", default=False, tags=["use_gpsd", "is_enabled"]),
        Env("_ADSBIM_FEEDER_HAS_GPSD", default=False, tags=["has_gpsd", "is_enabled"]),
        Env("_ADSBIM_STATE_DOCKER_CONCURRENT", default=True, tags=["docker_concurrent", "is_enabled"]),
        Env("_ADSBIM_STATE_TEMPERATURE_BLOCK", default=False, tags=["temperature_block", "is_enabled"]),
        Env("_ADSBIM_STATE_TEMP_SENSOR", default="", tags=["temp_sensor"]),
        Env("CPU_TEMPERATURE_PATH", default="/sys/class/thermal/thermal_zone0/temp", tags=["cpu_temperature_path"]),
        Env("_ADSBIM_STATE_HAS_DHT22", default=False, tags=["has_dht22", "is_enabled"]),
        Env("_ADSBIM_STATE_FREEDOM_UNITS", default=False, tags=["freedom_units", "is_enabled"]),
        #
        # Ultrafeeder config, used for all 4 types of Ultrafeeder instances
        Env("FEEDER_ULTRAFEEDER_CONFIG", default=[""], tags=["ultrafeeder_config"]),
        Env("ADSBLOL_UUID", default=[""], tags=["adsblol_uuid"]),
        Env("ADSBLOL_LINK", default=[""], tags=["adsblol_link"]),
        Env("ULTRAFEEDER_UUID", default=[""], tags=["ultrafeeder_uuid"]),
        Env("MLAT_PRIVACY", default=[False], tags=["mlat_privacy", "is_enabled"]),
        Env("MLAT_ENABLE", default=[True], tags=["mlat_enable", "is_enabled"]),
        Env(
            "FEEDER_TAR1090_USEROUTEAPI",
            default=[True],
            tags=["route_api", "is_enabled", "false_is_zero"],
        ),
        Env(
            "FEEDER_TAR1090_CONFIGJS_APPEND",
            default="",
            tags=["tar1090_configjs_append"],
        ),
        Env(
            "FEEDER_TAR1090_IMAGE_CONFIG_LINK",
            default="http://HOSTNAME:80/",
            tags=["tar1090_image_config_link"],
        ),
        Env("_ASDBIM_CSS_THEME", default="auto", tags=["css_theme"]),
        Env("_ASDBIM_TAR1090_QUERY_PARAMS", default="", tags=["tar1090_query_params"]),
        Env("GRAPHS1090_OTHER_TEMP1", default="", tags=["graphs1090_other_temp1"]),
        # 978
        # start the container (integrated / micro) or the replay
        Env("FEEDER_ENABLE_UAT978", default=[False], tags=["uat978", "is_enabled"]),
        Env(
            "FEEDER_UAT_REPLAY978",
            default=[""],
            tags=["replay978"],
        ),
        # hostname ultrafeeder uses to get 978 data
        Env("FEEDER_UAT978_HOST", default=[""], tags=["978host"]),
        Env("FEEDER_RB_UAT978_HOST", default=[""], tags=["rb978host"]),
        # add the URL to the dump978 map
        Env("FEEDER_URL_978", default=[""], tags=["978url"]),
        # URL to get Airspy stats (used in stage2)
        Env("FEEDER_URL_AIRSPY", default=[""], tags=["airspyurl"]),
        # port for Airspy stats (used in micro feeder and handed to stage2 via base_info)
        Env("FEEDER_AIRSPY_PORT", default=8070, tags=["airspyport"]),
        # URL to get remote 1090 stats data (for gain, %-age of strong signals, and signal graph)
        Env("FEEDER_URL_RTLSDR", default=[""], tags=["rtlsdrurl"]),
        # magic setting for piaware to get 978 data
        Env("FEEDER_PIAWARE_UAT978", default=[""], tags=["978piaware"]),
        # Misc
        Env(
            "_ADSBIM_HEYWHATSTHAT_ENABLED",
            default=[False],
            tags=["heywhatsthat", "is_enabled"],
        ),
        Env(
            "FEEDER_HEYWHATSTHAT_ID",
            default=[""],
            tags=["heywhatsthat_id", "key"],
        ),
        # Other aggregators keys
        Env(
            "FEEDER_FR24_SHARING_KEY",
            default=[""],
            tags=["flightradar", "key"],
        ),
        Env(
            "FEEDER_FR24_UAT_SHARING_KEY",
            default=[""],
            tags=["flightradar_uat", "key"],
        ),
        Env(
            "FEEDER_PIAWARE_FEEDER_ID",
            default=[""],
            tags=["flightaware", "key"],
        ),
        Env(
            "FEEDER_RADARBOX_SHARING_KEY",
            default=[""],
            tags=["radarbox", "key"],
        ),
        # radarbox station number used for status link
        Env(
            "FEEDER_RADARBOX_SN",
            default=[""],
            tags=["radarbox", "sn"],
        ),
        # radarbox key that was set when the station number was determined
        # if it doesn't match the currently set share key, determine new station number
        Env(
            "_ADSBIM_STATE_FEEDER_RADARBOX_SN_KEY",
            default=[""],
            tags=["radarbox", "snkey"],
        ),
        Env(
            "FEEDER_RB_THERMAL_HACK",
            is_mandatory=False,
            default="",
            tags=["rbthermalhack"],
        ),
        Env(
            "FEEDER_PLANEFINDER_SHARECODE",
            default=[""],
            tags=["planefinder", "key"],
        ),
        Env(
            "PF_RADAR_STICK_ENABLED",
            tags=["pf_radar_stick", "is_enabled"],
        ),
        Env(
            "FEEDER_ADSBHUB_STATION_KEY",
            default=[""],
            tags=["adsbhub", "key"],
        ),
        Env(
            "FEEDER_OPENSKY_USERNAME",
            default=[""],
            tags=["opensky", "user"],
        ),
        Env(
            "FEEDER_OPENSKY_SERIAL",
            default=[""],
            tags=["opensky", "key"],
        ),
        Env(
            "FEEDER_RV_FEEDER_KEY",
            default=[""],
            tags=["radarvirtuel", "key"],
        ),
        Env("FEEDER_RV_STATION_UID", default=[""], tags=["rv_station_uid"]),
        Env("FEEDER_RV_STATION_ID", default=[""], tags=["rv_station_id"]),
        Env(
            "FEEDER_PLANEWATCH_API_KEY",
            default=[""],
            tags=["planewatch", "key"],
        ),
        Env(
            "FEEDER_1090UK_API_KEY",
            default=[""],
            tags=["1090uk", "key"],
        ),
        Env(
            "FEEDER_SM_USERNAME",
            default=[""],
            tags=["sdrmap", "user"],
        ),
        Env(
            "FEEDER_SM_PASSWORD",
            default=[""],
            tags=["sdrmap", "key"],
        ),
        # ADSB.im specific
        Env("_ADSBIM_AGGREGATORS_SELECTION", default="individual", tags=["aggregator_choice"]),
        Env("_ADSBIM_BASE_VERSION", default="", tags=["base_version", "norestore"]),
        Env("_ADSBIM_STATE_PREVIOUS_VERSION", "", tags=["previous_version", "norestore"]),
        Env("_ADSBIM_SEEN_CHANGELOG", default=True, tags=["seen_changelog"]),
        Env("_ADSBIM_STATE_BOARD_NAME", tags=["board_name", "norestore"]),
        # ports used by our proxy system
        Env("AF_WEBPORT", default=80, tags=["webport", "norestore"]),
        Env("AF_DAZZLE_PORT", default=9999, tags=["dazzleport", "norestore"]),
        Env("AF_ACARSHUB_PORT", default=8090, tags=["acarshubport", "norestore"]),
        Env("AF_AISCATCHER_PORT", default=9990, tags=["aiscatcherport", "norestore"]),
        Env("AF_RADIOSONDE_PORT", default=9989, tags=["radiosondeport", "norestore"]),
        Env("AF_TAR1090_PORT", default=8080, tags=["tar1090port", "norestore"]),
        Env("AF_TAR1090_PORT_ADJUSTED", default=8080, tags=["tar1090portadjusted"]),
        Env("AF_NANO_TAR1090_PORT_ADJUSTED", default=8080, tags=["nanotar1090portadjusted"]),
        Env("AF_UAT978_PORT", default=9780, tags=["uatport", "norestore"]),
        Env("AF_PIAWAREMAP_PORT", default=8081, tags=["piamapport", "norestore"]),
        Env("AF_PIAWARESTAT_PORT", default=8082, tags=["piastatport", "norestore"]),
        Env("AF_FLIGHTRADAR_PORT", default=8754, tags=["frport"]),
        Env("AF_PLANEFINDER_PORT", default=30053, tags=["pfport"]),
        Env("AF_SKYSTATS_PORT", default=5173, tags=["skystatsport", "norestore"]),
        Env("AF_DOCKER_IPV6", default=False, tags=["docker_ipv6", "is_enabled", "norestore"]),
        Env("AF_TELEGRAF_ADSB", default=False, tags=["telegraf_adsb", "is_enabled"]),
        Env("TELEGRAF_URL_1090", default="", tags=["telegraf_url_1090"]),
        Env("TELEGRAF_URL_978", default="", tags=["telegraf_url_978"]),
        Env("TELEGRAF_HOST_978", default="", tags=["telegraf_host_978"]),
        Env("HEALTHCHECK_URL", default="", tags=["healthcheck_url"]),
        Env("HEALTHCHECK_NOPLANE_HOURS_1090", default=24.0, tags=["healthcheck_noplane_hours_1090"]),
        Env("HEALTHCHECK_NOPLANE_HOURS_978", default=168.0, tags=["healthcheck_noplane_hours_978"]),
        Env("HEALTHCHECK_NOACARS_HOURS", default=24.0, tags=["healthcheck_noacars_hours"]),
        Env("HEALTHCHECK_FAIL_REASON", default="", tags=["healthcheck_fail_reason"]),
        Env("_ADSBIM_STATE_PACKAGE", tags=["pack", "norestore"]),
        Env(
            "_ADSBIM_STATE_IMAGE_NAME",
            default_call=lambda: (
                FEEDER_IMAGE_NAME_FILE.read_text().strip()
                if FEEDER_IMAGE_NAME_FILE.exists()
                else "ADS-B Feeder Image prior to v0.12"
            ),
            tags=["image_name", "norestore"],
        ),
        # legacy secure image state, now handled via separate file
        # keep it around to handle updates from before the changeover
        # and easy checks in webinterface
        Env(
            "AF_IS_SECURE_IMAGE",
            default=False,
            tags=["secure_image", "is_enabled", "norestore"],
        ),
        Env("_ADSBIM_WEB_AUTH_ENABLED", default=False, tags=["web_auth_enabled"]),
        Env("_ADSBIM_WEB_AUTH_USERNAME", default="", tags=["web_auth_username"]),
        Env("_ADSBIM_WEB_AUTH_PASSWORD_HASH", default="", tags=["web_auth_password"]),
        Env("_ADSBIM_APP_SECRET", default="", tags=["app_secret"]),
        #
        # if a configured SDR disappears, reboot the feeder. Wait the specified time, don't do it more than max times
        Env("_ADSBIM_REBOOT_ON_MISSING_SDR", default=False, tags=["reboot_on_missing_sdr", "is_enabled"]),
        Env("_ADSBIM_ROMS_WAIT", default=60, tags=["roms_wait"]),
        Env("_ADSBIM_ROMS_MAX", default=5, tags=["roms_max"]),
        #
        Env(
            "AF_APP_INIT_DONE",
            default=False,
            tags=["app_init_done", "is_enabled", "norestore"],
        ),
        Env(
            "AF_IS_FLIGHTRADAR24_ENABLED",
            default=[False],
            tags=["other_aggregator", "is_enabled", "flightradar"],
        ),
        Env(
            "AF_IS_PLANEWATCH_ENABLED",
            default=[False],
            tags=["other_aggregator", "is_enabled", "planewatch"],
        ),
        Env(
            "AF_IS_FLIGHTAWARE_ENABLED",
            default=[False],
            tags=["other_aggregator", "is_enabled", "flightaware"],
        ),
        Env(
            "AF_IS_RADARBOX_ENABLED",
            default=[False],
            tags=["other_aggregator", "is_enabled", "radarbox"],
        ),
        Env(
            "AF_IS_PLANEFINDER_ENABLED",
            default=[False],
            tags=["other_aggregator", "is_enabled", "planefinder"],
        ),
        Env(
            "AF_IS_ADSBHUB_ENABLED",
            default=[False],
            tags=["other_aggregator", "is_enabled", "adsbhub"],
        ),
        Env(
            "AF_IS_OPENSKY_ENABLED",
            default=[False],
            tags=["other_aggregator", "is_enabled", "opensky"],
        ),
        Env(
            "AF_IS_RADARVIRTUEL_ENABLED",
            default=[False],
            tags=["other_aggregator", "is_enabled", "radarvirtuel"],
        ),
        Env(
            "AF_IS_1090UK_ENABLED",
            default=[False],
            tags=["other_aggregator", "is_enabled", "1090uk"],
        ),
        Env(
            "AF_IS_SDRMAP_ENABLED",
            default=[False],
            tags=["other_aggregator", "is_enabled", "sdrmap"],
        ),
        Env(
            "AF_IS_AIRSPY_ENABLED",
            tags=["airspy", "is_enabled"],
        ),
        Env(
            "AF_IS_SDRPLAY_ENABLED",
            tags=["sdrplay", "is_enabled"],
        ),
        Env(
            "AF_IS_SDRPLAY_LICENSE_ACCEPTED",
            tags=["sdrplay_license_accepted", "is_enabled"],
        ),
        Env(
            "AF_IS_SDRPLAY_IGNORE_SERIAL",
            default=False,
            tags=["sdrplay_ignore_serial", "is_enabled"],
        ),
        Env(
            "_ADSBIM_STATE_JOURNAL_CONFIGURED",
            default=False,
            tags=["journal_configured", "is_enabled", "norestore"],
        ),
        Env(
            "_ADSBIM_STATE_IS_SSH_CONFIGURED",
            tags=["ssh_configured", "is_enabled", "norestore"],
        ),
        Env(
            "AF_IS_BASE_CONFIG_FINISHED",
            default=False,
            tags=["base_config", "is_enabled"],
        ),
        Env(
            "_ADSBIM_STATE_AGGREGATORS_CHOSEN",
            default=False,
            tags=["aggregators_chosen"],
        ),
        Env("_ADSBIM_STATE_ACARS_AGGREGATORS_CHOSEN", default=False, tags=["acars_aggregators_chosen", "is_enabled"]),
        Env("_ADSBIM_STATE_AIS_AGGREGATORS_CHOSEN", default=False, tags=["ais_aggregators_chosen", "is_enabled"]),
        Env(
            "AF_IS_NIGHTLY_BASE_UPDATE_ENABLED",
            tags=["nightly_base_update", "is_enabled"],
        ),
        Env(
            "AF_IS_NIGHTLY_FEEDER_UPDATE_ENABLED",
            tags=["nightly_feeder_update", "is_enabled"],
        ),
        Env(
            "_ADSBIM_STATE_ZEROTIER_KEY",
            tags=["zerotierid", "key"],
        ),
        Env(
            "_ADSBIM_STATE_TAILSCALE_LOGIN_LINK",
            tags=["tailscale_ll"],
            default="",
        ),
        Env(
            "_ADSBIM_STATE_TAILSCALE_NAME",
            tags=["tailscale_name"],
            default="",
        ),
        Env(
            "_ADSBIM_STATE_TAILSCALE_EXTRA_ARGS",
            tags=["tailscale_extras"],
        ),
        Env(
            "_ADSBIM_STATE_NETBIRD_MANAGEMENT_URL",
            tags=["netbird_management_url"],
            default="",
        ),
        Env(
            "_ADSBIM_STATE_NETBIRD_SETUP_KEY",
            tags=["netbird_setup_key", "key"],
            default="",
        ),
        Env(
            "_ADSBIM_STATE_NETBIRD_REGISTERED",
            tags=["netbird_registered"],
            default=False,
        ),
        Env(
            "_ADSBIM_STATE_EXTRA_ENV",
            tags=["ultrafeeder_extra_env"],
        ),
        # Ultrafeeder config
        Env(
            "_ADSBIM_STATE_ADSBX_FEEDER_ID",
            default=[""],
            tags=["adsbxfeederid"],
        ),
        Env("_ADSBIM_STATE_ADSBX_FEEDER_ID_UUID", default=[""], tags=["adsbxfeederid_uuid"]),
        Env(
            "_ADSBIM_STATE_ALIVE_MAP_LINK",
            default=[""],
            tags=["alivemaplink"],
        ),
        Env(
            "_ADSBIM_STATE_ULTRAFEEDER_EXTRA_ARGS",
            tags=["ultrafeeder_extra_args"],
        ),
        Env(
            "_ADSBIM_STATE_ULTRAFEEDER_EXTRA_ARGS_MICROSITES",
            tags=["ultrafeeder_extra_args_microsites"],
        ),
        Env(
            "_ADSBIM_STATE_ACARS_EXTRA_FEEDS",
            tags=["acars_extra_feeds"],
        ),
        Env(
            "FEEDER_TAR1090_ENABLE_AC_DB",
            default=True,
            tags=["tar1090_ac_db", "is_enabled"],
        ),
        Env(
            "FEEDER_MLATHUB_DISABLE",
            default=False,
            tags=["mlathub_disable", "is_enabled"],
        ),
        Env(
            "FEEDER_MLATHUB_ENABLE",
            default=True,
            tags=["mlathub_enable", "is_enabled"],
        ),
        Env(
            "_ADSBIM_STATE_REMOTE_SDR",
            default="",
            tags=["remote_sdr"],
        ),
        Env(
            "_ADSBIM_STATE_LAST_DNS_CHECK",
            tags=["dns_state", "norestore"],
        ),
        Env(
            "_ADSBIM_STATE_FEEDER_IP",
            tags=["feeder_ip", "norestore"],
        ),
        Env(
            "_ADSBIM_STATE_UNDER_VOLTAGE",
            tags=["under_voltage", "norestore"],
        ),
        Env(
            "_ADSBIM_STATE_LOW_DISK",
            tags=["low_disk", "norestore"],
        ),
        Env(
            "AF_IS_STAGE2",
            default=False,
            tags=["stage2", "is_enabled"],
        ),
        Env("AF_STAGE2_NANOFEEDER", default=False, tags=["stage2_nano", "is_enabled"]),
        Env("AF_STAGE2_NANOFEEDER_2", default=False, tags=["stage2_nano_2", "is_enabled"]),
        Env("AF_NANO_BEAST_PORT", default="30005", tags=["nano_beast_port"]),
        Env("AF_NANO_BEASTREDUCE_PORT", default="30006", tags=["nano_beastreduce_port"]),
        Env(
            "AF_NUM_MICRO_SITES",
            default=0,
            tags=["num_micro_sites"],
        ),
        Env("AF_MICRO_IP", default=[""], tags=["mf_ip"]),
        Env("AF_MICRO_PORT", default=[""], tags=["mf_port"]),
        Env("AF_MICRO_BROFM", default=[False], tags=["mf_brofm", "is_enabled"]),
        Env(
            "AF_MICRO_BROFM_CAPABLE",
            default=[False],
            tags=["mf_brofm_capable", "is_enabled"],
        ),
        Env("AF_FEEDER_VERSION", default=[""], tags=["mf_version"]),
        Env("AF_FEEDER_INITIAL_VERSION", default="", tags=["initial_version"]),
        # and now all the ACARS and friends stuff
        Env("ACARS_IS_ENABLED", default=False, tags=["acars", "is_enabled"]),
        Env("AF_IS_ACARSHUB_ENABLED", default=False, tags=["acarshub", "is_enabled"]),
        Env("AF_IS_ACARSDEC_ENABLED", default=False, tags=["acarsdec", "is_enabled"]),
        Env("AF_RUN_ACARSDEC", default=False, tags=["run_acarsdec", "is_enabled"]),
        Env("AF_IS_ACARSDEC2_ENABLED", default=False, tags=["acarsdec2", "is_enabled"]),
        Env("AF_RUN_ACARSDEC2", default=False, tags=["run_acarsdec2", "is_enabled"]),
        Env("FEEDER_SERIAL_ACARS", tags=["acarsserial"]),
        Env("FEEDER_SERIAL_ACARS_RTL", tags=["acarsserial_rtl"]),
        Env("FEEDER_SERIAL_ACARS_AIRSPY", tags=["acarsserial_airspy"]),
        Env("FEEDER_SERIAL_ACARS2", tags=["acars_2serial"]),
        Env("FEEDER_SERIAL_ACARS2_RTL", tags=["acars_2serial_rtl"]),
        Env("FEEDER_SERIAL_ACARS2_AIRSPY", tags=["acars_2serial_airspy"]),
        Env("FEEDER_SERIAL_VDL2", tags=["vdl2serial"]),
        Env("FEEDER_SERIAL_VDL2_RTL", tags=["vdl2serial_rtl"]),
        Env("FEEDER_SERIAL_HFDL", tags=["hfdlserial"]),
        Env("ACARS_SDR_STRING", default="", tags=["acars_sdr_string"]),
        Env("ACARS_GAIN", default="", tags=["acarsgain"]),
        Env("ACARS_FREQUENCIES", default="", tags=["acars_frequencies"]),
        Env("ACARS_BIASTEE", default=False, tags=["acarsbiastee", "is_enabled"]),
        Env("ACARS2_SDR_STRING", default="", tags=["acars_2_sdr_string"]),
        Env("ACARS2_GAIN", default="", tags=["acars_2gain"]),
        Env("ACARS2_FREQUENCIES", default="", tags=["acars_2_frequencies"]),
        Env("ACARS2_BIASTEE", default=False, tags=["acars2biastee", "is_enabled"]),
        Env("AF_IS_ACARS_ROUTER_ENABLED", default=False, tags=["acars_router", "is_enabled"]),
        Env("AF_IS_ACARS2POS_ENABLED", default=False, tags=["acars2pos", "is_enabled"]),
        Env("AF_IS_DUMPVDL2_ENABLED", default=False, tags=["dumpvdl2", "is_enabled"]),
        Env("AF_RUN_DUMPVDL2", default=False, tags=["run_dumpvdl2", "is_enabled"]),
        Env("VDL2_SDR_STRING", default="", tags=["vdl2_sdr_string"]),
        Env("VDL2_GAIN", default="", tags=["vdl2gain"]),
        Env("VDL2_DEVICE_BIASTEE", default=False, tags=["vdl2biastee", "is_enabled"]),
        Env("VDL2_DEVICE_SETTINGS", default="", tags=["vdl2devicesettings"]),
        Env("VDL2_FREQUENCIES", default="", tags=["vdl2_frequencies"]),
        Env("AF_IS_DUMPHFDL_ENABLED", default=False, tags=["dumphfdl", "is_enabled"]),
        Env("AF_RUN_DUMPHFDL", default=False, tags=["run_dumphfdl", "is_enabled"]),
        Env("AF_IS_HFDLOBSERVER_ENABLED", default=False, tags=["hfdlobserver", "is_enabled"]),
        Env("AF_RUN_HFDLOBSERVER", default=False, tags=["run_hfdlobserver", "is_enabled"]),
        Env("HFDLOBSERVER_FEED_ID", default="", tags=["hfdlobserver_feed_id"]),
        Env("HFDLOBSERVER_IP", default="", tags=["hfdlobserver_ip"]),
        Env("HFDL_SDR_STRING", default="", tags=["hfdl_sdr_string"]),
        Env("HFDL_GAIN_TYPE", default="--gain", tags=["hfdlgaintype"]),
        Env("HFDL_GAIN", default="", tags=["hfdlgain"]),
        Env("HFDL_SAMPLERATE", default="", tags=["hfdl_samplerate"]),
        Env("HFDL_FREQUENCIES", default="", tags=["hfdl_frequencies"]),
        Env("ACARSHUB_DATA_PATH", default="/run/acars_data", tags=["acarshub_data_path"]),
        Env("FEEDER_ACARSHUB_EXTERNAL_ACARS", default="external", tags=["acarshub_acars"]),
        Env("FEEDER_ACARSHUB_EXTERNAL_VDL2", default="external", tags=["acarshub_vdl2"]),
        Env("FEEDER_ACARSHUB_EXTERNAL_HFDL", default="external", tags=["acarshub_hfdl"]),
        Env("FEEDER_ACARS_ENABLE_ADSB", default=True, tags=["acars_adsb", "is_enabled"]),
        Env("ACARS_FEED_ID", default="", tags=["acars_feed_id"]),
        Env("ACARS2_FEED_ID", default="", tags=["acars_2_feed_id"]),
        Env("VDL2_FEED_ID", default="", tags=["vdl2_feed_id"]),
        Env("HFDL_FEED_ID", default="", tags=["hfdl_feed_id"]),
        Env("FEED_ACARS_ADSBITALIA", default=[False], tags=["feed_acars_adsbitalia", "is_enabled"]),
        Env("FEED_ACARS_AIRFRAMES", default=[False], tags=["feed_acars_airframes", "is_enabled"]),
        Env("FEED_ACARS_AVDELPHI", default=[False], tags=["feed_acars_avdelphi", "is_enabled"]),
        Env("FEED_ACARS_ACARSDRAMA", default=[False], tags=["feed_acars_acarsdrama", "is_enabled"]),
        Env("FEED_ACARS_ADSBLOL", default=[False], tags=["feed_acars_adsblol", "is_enabled"]),
        Env("FEED_ACARS_FLIGHTDECK", default=[False], tags=["feed_acars_flightdeck", "is_enabled"]),
        Env("FEED_ACARS_AVIOADSB", default=[False], tags=["feed_acars_avioadsb", "is_enabled"]),
        Env("FEED_ACARS_SQUAWK", default=[False], tags=["feed_acars_squawk", "is_enabled"]),
        # note that the ACARS and VDL Mode 2 strings start with a semicolon but HFDL does not -- see acars_router.yml
        Env("FEED_STRING_ACARS_UDP", default="", tags=["feed_string_acars_udp"]),
        Env("FEED_STRING_ACARS_TCP", default="", tags=["feed_string_acars_tcp"]),
        Env("FEED_STRING_VDL2_UDP", default="", tags=["feed_string_vdl2_udp"]),
        Env("FEED_STRING_VDL2_TCP", default="", tags=["feed_string_vdl2_tcp"]),
        Env("FEED_STRING_HFDL_UDP", default="", tags=["feed_string_hfdl_udp"]),
        Env("FEED_STRING_HFDL_TCP", default="", tags=["feed_string_hfdl_tcp"]),
        # AIS related stuff
        Env("AF_IS_SHIPFEEDER_ENABLED", default=False, tags=["shipfeeder", "is_enabled"]),
        Env("AF_RUN_SHIPFEEDER", default=False, tags=["run_shipfeeder", "is_enabled"]),
        Env("AIS_SX_EXTRA_OPTIONS", default="", tags=["ais_sx_extra_options"]),
        Env("AIS_STATION_NAME", default="", tags=["ais_station_name"]),
        Env("AIS_SDR_TYPE", default="", tags=["ais_sdr_type"]),
        Env("AIS_DEVICE_SERIAL", default="", tags=["aisserial"]),
        Env("AIS_DEVICE_GAIN", default="", tags=["aisgain"]),
        Env("AIS_DEVICE_PPM", default="", tags=["ais_device_ppm"]),
        Env("AIS_DEVICE_BIASTEE", default=False, tags=["aisbiastee", "is_enabled"]),
        Env("AIS_DEVICE_BANDWIDTH", default="", tags=["ais_device_bandwidth"]),
        Env("AISCATCHER_DECODER_AFC_WIDE", default="", tags=["aiscatcher_decoder_afc_wide"]),
        Env("AIS_FEED_ARKSIGNAL", default=[False], tags=["ais_feed_arksignal", "is_enabled"]),
        Env("AIS_FEED_AISVESSELTRACKER", default=[False], tags=["ais_feed_aisvesseltracker", "is_enabled"]),
        Env("AIS_FEED_ADSBITALIA", default=[False], tags=["ais_feed_adsbitalia", "is_enabled"]),
        Env("AIS_FEED_AIRFRAMES", default=[False], tags=["ais_feed_airframes", "is_enabled"]),
        Env("AIS_FEED_ADSBNETWORK", default=[False], tags=["ais_feed_adsbnetwork", "is_enabled"]),
        Env("AIS_FEED_AISCATCHER", default=[False], tags=["ais_feed_aiscatcher", "is_enabled"]),
        Env("AIS_AISCOMMONS_SHAREDATA", default=[""], tags=["ais_feed_aiscommons", "is_enabled"]),
        Env("AIS_FEED_AISFRIENDS", default=[False], tags=["ais_feed_aisfriends", "is_enabled"]),
        Env("AIS_FEED_AISHUB", default=[False], tags=["ais_feed_aishub", "is_enabled"]),
        Env("AIS_FEED_AISTRAIL", default=[False], tags=["ais_feed_aistrail", "is_enabled"]),
        Env("AIS_FEED_PELYR", default=[False], tags=["ais_feed_pelyr", "is_enabled"]),
        Env("AIS_FEED_GANGWAY", default=[False], tags=["ais_feed_gangway", "is_enabled"]),
        Env("AIS_FEED_AISAPRSFI", default=[False], tags=["ais_feed_aisaprsfi", "is_enabled"]),
        Env("AIS_FEED_AISBOATBEACON", default=[False], tags=["ais_feed_boatbeacon", "is_enabled"]),
        Env("AIS_FEED_AISHPRADAR", default=[False], tags=["ais_feed_ais_hpradar", "is_enabled"]),
        Env("AIS_MLATUK_SHAREDATA", default=[""], tags=["ais_feed_mlatuk", "is_enabled"]),
        Env("AIS_FEED_AISMARINETRAFFIC", default=[False], tags=["ais_feed_marinetraffic", "is_enabled"]),
        Env("AIS_FEED_MASTCHAIN", default=[False], tags=["ais_feed_mastchain", "is_enabled"]),
        Env("AIS_FEED_AISMYSHIPTRACKING", default=[False], tags=["ais_feed_myshiptracking", "is_enabled"]),
        Env("AIS_OPENWATERS_SHAREDATA", default=[""], tags=["ais_feed_openwaters", "is_enabled"]),
        Env("AIS_FEED_SDRMAP", default=[False], tags=["ais_feed_sdrmap", "is_enabled"]),
        Env("AIS_SDRMAP_USER", default=[""], tags=["ais_sdrmap_user"]),
        Env("AIS_SHIPFINDER_SHAREDATA", default=[""], tags=["ais_feed_shipfinder", "is_enabled"]),
        Env("AIS_FEED_SANNETWORK", default=[False], tags=["ais_feed_sannetwork", "is_enabled"]),
        Env("AIS_FEED_SKYDEX", default=[False], tags=["ais_feed_skydex", "is_enabled"]),
        Env("AIS_FEED_SHIPPINGEXPLORER", default=[False], tags=["ais_feed_shippingexplorer", "is_enabled"]),
        Env("AIS_FEED_ULSTERRADAR", default=[False], tags=["ais_feed_ulsterradar", "is_enabled"]),
        Env("AIS_FEED_SHIPXPLORER", default=[False], tags=["ais_feed_shipxplorer", "is_enabled"]),
        # "station" feeds via sxfeeder and registers the station, "udp" only sends data to a
        # dedicated UDP port; empty means "not chosen yet" and is inferred from the other settings
        Env("_ADSBIM_STATE_AIS_SHIPXPLORER_METHOD", default=[""], tags=["ais_shipxplorer_method"]),
        Env("AIS_FEED_VESSELFINDER", default=[False], tags=["ais_feed_vesselfinder", "is_enabled"]),
        Env("AIS_FEED_TELLTALE", default=[False], tags=["ais_feed_telltale", "is_enabled"]),
        Env("AIS_FEED_VESSELTRACKER", default=[False], tags=["ais_feed_vesseltracker", "is_enabled"]),
        Env("AIS_ARKSIGNAL_FEEDER_KEY", default=[""], tags=["ais_arksignal_feeder_key"]),
        Env("AIS_AISVESSELTRACKER_UDP_PORT", default=[""], tags=["ais_aisvesseltracker_udp_port"]),
        Env("AIS_ADSBITALIA_STATION_ID", default=[""], tags=["ais_adsbitalia_station_id"]),
        Env("AIS_AIRFRAMES_STATION_ID", default=[""], tags=["ais_airframes_station_id"]),
        Env("AISCATCHER_FEEDER_KEY", default=[""], tags=["aiscatcher_feeder_key"]),
        Env("AISCOMMONS_UDP_PORT", default=[""], tags=["aiscommons_udp_port"]),
        Env("AISFRIENDS_UDP_PORT", default=[""], tags=["aisfriends_udp_port"]),
        Env("AISHUB_UDP_PORT", default=[""], tags=["aishub_udp_port"]),
        Env("AIS_AISTRAIL_FEEDER_KEY", default=[""], tags=["ais_aistrail_feeder_key"]),
        Env("AIS_GANGWAY_FEEDER_KEY", default=[""], tags=["ais_gangway_feeder_key"]),
        Env("AIS_PELYR_STATION_ID", default=[""], tags=["ais_pelyr_station_id"]),
        Env("AIS_PELYR_FEEDER_KEY", default=[""], tags=["ais_pelyr_feeder_key"]),
        Env("AIS_APRSFI_STATION_ID", default=[""], tags=["ais_aprsfi_station_id"]),
        Env("AIS_APRSFI_FEEDER_KEY", default=[""], tags=["ais_aprsfi_feeder_key"]),
        Env("AIS_BOATBEACON_UDP_PORT", default=[""], tags=["ais_boatbeacon_udp_port"]),
        Env("AIS_HPRADAR_UDP_PORT", default=["4010"], tags=["ais_hpradar_udp_port"]),
        Env("AIS_MASTCHAIN_STATION_ID", default=[""], tags=["ais_mastchain_station_id"]),
        Env("AIS_MASTCHAIN_FEEDER_KEY", default=[""], tags=["ais_mastchain_feeder_key"]),
        Env("AIS_MARINETRAFFIC_UDP_PORT", default=[""], tags=["ais_marinetraffic_udp_port"]),
        Env("AIS_MYSHIPTRACKING_UDP_PORT", default=[""], tags=["ais_myshiptracking_udp_port"]),
        Env("AIS_RADARVIRTUEL_FEEDER_KEY", default=[""], tags=["ais_radarvirtuel_feeder_key"]),
        Env("AIS_RADARVIRTUEL_STATION_ID", default=[""], tags=["ais_radarvirtuel_station_id"]),
        Env("AIS_SANNETWORK_TCP_PORT", default=[""], tags=["ais_sannetwork_tcp_port"]),
        Env("AIS_SKYDEX_FEEDER_KEY", default=[""], tags=["ais_skydex_feeder_key"]),
        Env("AIS_SHIPPINGEXPLORER_UDP_PORT", default=[""], tags=["ais_shippingexplorer_udp_port"]),
        Env("AIS_ULSTERRADAR_STATION_ID", default=[""], tags=["ais_ulsterradar_station_id"]),
        Env("AIS_ULSTERRADAR_FEEDER_KEY", default=[""], tags=["ais_ulsterradar_feeder_key"]),
        Env("AIS_SHIPXPLORER_SHARING_KEY", default=[""], tags=["ais_shipxplorer_sharing_key"]),
        Env("AIS_SHIPXPLORER_SERIAL_NUMBER", default=[""], tags=["ais_shipxplorer_serial_number"]),
        Env("AIS_SHIPXPLORER_UDP_PORT", default=[""], tags=["ais_shipxplorer_udp_port"]),
        Env("AIS_VESSELFINDER_UDP_PORT", default=[""], tags=["ais_vesselfinder_udp_port"]),
        Env("AIS_TELLTALE_UDP_PORT", default=[""], tags=["ais_telltale_udp_port"]),
        Env("AIS_VESSELTRACKER_UDP_PORT", default=[""], tags=["ais_vesseltracker_udp_port"]),
        Env("AIS_SX_UDP_FEEDS", default=[""], tags=["ais_sx_udp_feeds"]),
        Env("AISCATCHER_UDP_INPUTS", default=[""], tags=["aiscatcher_udp_inputs"]),
        Env("TAR1090_AISCATCHER_URL", default="", tags=["tar1090_aiscatcher_url"]),
        Env("_ADSBIM_STATE_SHOW_SHIPS_ON_MAP", default=False, tags=["show_ships_on_map", "is_enabled"]),
        # Radiosonde related stuff
        Env("AF_IS_RADIOSONDE_ENABLED", default=False, tags=["sonde", "is_enabled"]),
        Env("AF_RUN_RADIOSONDE", default=False, tags=["run_sonde", "is_enabled"]),
        Env("SONDE_SDR_TYPE", default="", tags=["sonde_sdr_type"]),
        Env("SONDE_SDR_SERIAL", default="", tags=["sondeserial"]),
        Env("SONDE_SDR_GAIN", default="-1", tags=["sondegain"]),
        Env("SONDE_SDR_PPM", default="0", tags=["sonde_device_ppm"]),
        Env("SONDE_SDR_BIASTEE", default=False, tags=["sondebiastee", "is_enabled"]),
        Env("SONDE_MIN_FREQ", default="400.05", tags=["sonde_min_freq"]),
        Env("SONDE_MAX_FREQ", default="406.00", tags=["sonde_max_freq"]),
        Env("SONDE_CALLSIGN", default="ADSBIMDEFAULT", tags=["sonde_callsign"]),
        Env("SONDE_SHARE_POSITION", default="False", tags=["sonde_share_position"]),
        Env("SONDE_WEB_CONTROL", default="False", tags=["sonde_web_control"]),
        Env("SONDE_WEB_PASSWORD", default="none", tags=["sonde_web_password"]),
        # Skystats related stuff
        Env("AF_IS_SKYSTATS_ENABLED", default=False, tags=["skystats", "is_enabled"]),
        Env("AF_IS_SKYSTATS_DB_ENABLED", default=False, tags=["skystats_db", "is_enabled"]),
        Env("SKYSTATS_AIRCRAFT_JSON", default="http://ultrafeeder/data/aircraft.json", tags=["skystats_aircraft_json"]),
        Env("SKYSTATS_DB_HOST", default="skystats-db", tags=["skystats_db_host"]),
        Env("SKYSTATS_DB_PORT", default="5432", tags=["skystats_db_port"]),
        Env("SKYSTATS_DB_USER", default="skystats-user", tags=["skystats_db_user"]),
        Env("SKYSTATS_DB_PASSWORD", default="", tags=["skystats_db_password"]),
        Env("SKYSTATS_DB_NAME", default="skystats_db", tags=["skystats_db_name"]),
        Env("SKYSTATS_RADIUS", default="500", tags=["skystats_radius"]),
        Env("SKYSTATS_ABOVE_RADIUS", default="20", tags=["skystats_above_radius"]),
        Env("SKYSTATS_DOMESTIC_COUNTRY_ISO", default="", tags=["skystats_domestic_country_iso"]),
        Env("SKYSTATS_DB_DATA_PATH", default=str(ADSB_BASE_DIR / "skystats-db"), tags=["skystats_db_data_path"]),
    }
    for i in range(16):
        _env.add(Env(f"FEEDER_UNUSED_SERIAL_{i}", tags=[f"other-{i}"]))

    for name, conf in netconfigs.items():
        # generation / migration for existing uuids happens in app.py handle_implied_settings function
        _env.add(Env(f"ULTRAFEEDER_{name.upper()}_UUID", default=[""], tags=[name, "ultrafeeder", "uuid"]))

        # no migration required as the env var stays the same, it is simply autogenerated from netconfigs now (previously extra code for each agg)
        # special case flyitaly to keep current env var
        if name == "flyitaly":
            env_string = f"_ADSBIM_STATE_IS_ULTRAFEEDER_FLYITALYADSB_ENABLED"
        else:
            env_string = f"_ADSBIM_STATE_IS_ULTRAFEEDER_{name.upper()}_ENABLED"
        _env.add(Env(env_string, default=[False], tags=[name, "ultrafeeder", "is_enabled"]))

    # Container images
    # -- these names are magic and are used in yaml files and the structure
    #    of these names is used in scripting around that
    # the version of the adsb-setup app and the containers are linked and
    # there are subtle dependencies between them - so let's not include these
    # in backup/restore

    tag_for_name = {
        "ULTRAFEEDER_CONTAINER": "ultrafeeder",
        "FR24_CONTAINER": "flightradar",
        "FA_CONTAINER": "flightaware",
        "RB_CONTAINER": "radarbox",
        "PF_CONTAINER": "planefinder",
        "AH_CONTAINER": "adsbhub",
        "OS_CONTAINER": "opensky",
        "RV_CONTAINER": "radarvirtuel",
        "PW_CONTAINER": "planewatch",
        "TNUK_CONTAINER": "1090uk",
        "SDRMAP_CONTAINER": "sdrmap",
        "SKYSTATS_CONTAINER": "skystats",
    }
    try:
        with open(DOCKER_IMAGE_VERSIONS_FILE, "r") as file:
            for line in file:
                if line.startswith("#"):
                    continue
                items = line.replace("\n", "").split("=")
                if len(items) != 2:
                    print_err(f"docker.image.versions check line: {line}")
                    continue
                key = items[0]
                value = items[1]
                # .get(key, key) defaults to key for key DOZZLE_CONTAINER / ALPINE_CONTAINER, that's fine as we never need
                # to check if they are enabled as they are always enabled
                # this also defaults to key for the airspy and sdrplay container
                tag = tag_for_name.get(key, key)
                entry = Env(key, tags=[tag, "container", "norestore"])
                entry.value = value  # always use value from docker.image.versions as definitive source
                _env.add(entry)  # add to _env set
    except FileNotFoundError:
        # Distinguish between test environment (expected) and production (critical error)
        if os.environ.get("ADSB_TEST_ENV"):
            # Expected in test environment - no action needed
            pass
        else:
            # CRITICAL in production - log error for monitoring/debugging
            print_err(f"CRITICAL: Missing {DOCKER_IMAGE_VERSIONS_FILE}")
            print_err("Container versions not loaded - system may be unstable")
            print_err("This file should exist in production deployments")
    except Exception as e:
        # Unexpected errors should always be logged
        print_err(f"Error loading container versions from {DOCKER_IMAGE_VERSIONS_FILE}: {e}")
        # Don't raise - allow system to continue with degraded functionality

    @property
    def envs_for_envfile(self) -> dict[str, Union[str, int, bool]]:
        """Generate environment variables dictionary for .env file."""
        # read old values from env file so we can debug print only those that have changed
        old_values = read_values_from_env_file()

        def adjust_bool_impl(e: Env, value: Any) -> Union[str, bool, int]:
            if "false_is_zero" in e.tags:
                return "1" if is_true(value) else "0"
            if "false_is_empty" in e.tags:
                return "1" if is_true(value) else ""
            return is_true(value)

        def adjust_bool(e: Env, value: Any) -> Union[str, bool, int]:
            v = adjust_bool_impl(e, value)
            print_err(f"adjust_bool({e}, {e.tags}) = {v}", level=8)
            return v

        def adjust_heywhatsthat(value: list[Any]) -> list[str]:
            enabled = self.env_by_tags(["heywhatsthat", "is_enabled"])._value
            if type(enabled) != list:
                enabled = [enabled]
            new_value = []
            for i in range(len(value)):
                new_value.append(value[i] if i < len(enabled) and enabled[i] else "")  # guard: enabled may be shorter than value
            return new_value

        def value_for_env(e: Env, value: Any) -> Union[str, bool, int]:
            if type(value) == bool or "is_enabled" in e.tags:
                value = adjust_bool(e, value)

            # the env vars have no concept of None, convert to empty string
            if value == None or value == "None":
                value = ""

            if type(value) == str:
                # remove spaces
                value = value.strip()

                # docker compose does weird stuff if there are $ in the env vars
                # escape them using $$
                value = value.replace("$", "$$")

            return value

        ret = {}
        for e in self._env:

            def printChanged(descriptor: str, envKey: str, newValue: Any, oldValue: Any) -> None:
                # omit state vars as they are never in the env file so we don't know if they changed
                oldValue = str(oldValue)
                newValue = str(newValue)
                if oldValue != newValue and not envKey.startswith("_ADSBIM_STATE"):
                    emptyStringPrint = "''"
                    print_err(
                        f"{descriptor}: {envKey} = {emptyStringPrint if newValue == '' else newValue}",
                        level=2,
                    )

            if type(e._value) == list:
                if e._name == "FEEDER_HEYWHATSTHAT_ID":
                    actual_value = adjust_heywhatsthat(e._value)
                else:
                    actual_value = e._value

                for i in range(len(actual_value)):
                    suffix = "" if i == 0 else f"_{i}"
                    value = actual_value[i]
                    envKey = e._name + suffix

                    ret[envKey] = value_for_env(e, value)

                    printChanged("ENV_FILE LIST", envKey, ret[envKey], old_values.get(envKey))

            else:
                envKey = e._name

                ret[envKey] = value_for_env(e, e._value)

                printChanged("ENV_FILE OTHR", envKey, ret[envKey], old_values.get(envKey))

        # add convenience values
        # fmt: off
        ret["AF_FALSE_ON_STAGE2"] = "false" if self.is_enabled(["stage2"]) else "true"
        if self.is_enabled(["stage2"]):
            # use ports > 33000 for stage2 stuff
            stage2_running_port = 33000
            for i in range(1, self.env_by_tags("num_micro_sites").valueint + 1):
                ret[f"AF_TAR1090_PORT_{i}"] = (stage2_running_port := stage2_running_port + 1)
                ret[f"AF_PIAWAREMAP_PORT_{i}"] = (stage2_running_port := stage2_running_port + 1)
                ret[f"AF_PIAWARESTAT_PORT_{i}"] = (stage2_running_port := stage2_running_port + 1)
                ret[f"AF_FLIGHTRADAR_PORT_{i}"] = (stage2_running_port := stage2_running_port + 1)
                ret[f"AF_PLANEFINDER_PORT_{i}"] = (stage2_running_port := stage2_running_port + 1)
                site_name = self.env_by_tags("site_name").list_get(i)
                ret[f"GRAPHS1090_WWW_TITLE_{i}"] = f"{site_name} graphs1090 stats"
                ret[f"GRAPHS1090_WWW_HEADER_{i}"] = f"Performance Graphs: {site_name}"
        self._env_file_vals = ret
        return ret
        # fmt: on

    @property
    def env_values(self) -> dict[str, Any]:
        """Get dictionary of environment variable names to values."""
        return {e.name: e._value for e in self._env}

    @property
    def stage2_envs(self) -> list[Env]:
        """Get list of environment variables that are lists (for stage2)."""
        return [e for e in self._env if e.is_list]

    # helper function to find env by name
    def env(self, name: str) -> Optional[Env]:
        for e in self._env:
            if e.name == name:
                return e
        return None

    # helper function to find env by tags
    # Return only if there is one env with all the tags,
    # Raise error if there are more than one match
    def env_by_tags(self, _tags: Union[str, list[str]]) -> Env:
        if type(_tags) == str:
            tags = [_tags]
        elif type(_tags) == list:
            tags = _tags
        else:
            raise Exception(f"env_by_tags called with invalid argument {_tags} of type {type(_tags)}")
        if not tags:
            raise Exception(f"env_by_tags called with no tags")

        # make the list a tuple so it's hashable
        tags_tuple = tuple(tags)
        cached = self._env_by_tags_dict.get(tags_tuple)
        if cached:
            return cached

        matches: list[Env] = []
        for e in self._env:
            if not e.tags:
                stack_info(f"{e} has no tags")
            if all(t in e.tags for t in tags):
                matches.append(e)
        if len(matches) == 0:
            raise Exception(f"No Env for tags {tags}")
        if len(matches) > 1:
            stack_info(f"More than one match for tags {tags}")
            for e in matches:
                print_err(f"  {e}")

        self._env_by_tags_dict[tags_tuple] = matches[0]
        return matches[0]

    def _get_enabled_env_by_tags(self, tags: list[str]) -> Env:
        """Get environment variable with is_enabled tag appended."""
        # we append is_enabled to tags
        tags.append("is_enabled")
        # stack_info(f"taglist {tags} gets us env {self.env_by_tags(tags)}")
        return self.env_by_tags(tags)

    # helper function to see if something is enabled
    def is_enabled(self, tags: Union[str, list[str]]) -> bool:
        """Check if feature/aggregator is enabled by tags."""
        if isinstance(tags, str):
            tags_list: list[str] = [tags]
        else:
            tags_list = tags
        e = self._get_enabled_env_by_tags(tags_list)
        if type(e._value) == list:
            ret = is_true(e.list_get(0))
            stack_info(f"is_enabled called on list: {e}[0] = {ret}")
            return ret
        return is_true(e._value)

    # helper function to see if list element is enabled
    def list_is_enabled(self, tags: Union[str, list[str]], idx: int) -> bool:
        """Check if list element at index is enabled by tags."""
        if isinstance(tags, str):
            tags_list: list[str] = [tags]
        else:
            tags_list = tags
        e = self._get_enabled_env_by_tags(tags_list)
        ret = is_true(e.list_get(idx)) if e else False
        # print_err(f"list_is_enabled: {e}[{idx}] = {ret}", level=8)
        return ret

#!/bin/bash
#
# this script can do some housekeeping tasks before the adsb-setup
# is (re)started

if [ -f /opt/adsb/verbose ] ; then
    mkdir -p /opt/adsb/config
    mv /opt/adsb/verbose /opt/adsb/config/verbose
fi

echo "$(date -u +"%FT%T.%3NZ") adsb-setup: pre-start.sh"

kill_wait_app() {
    PORT=$(grep AF_WEBPORT /opt/adsb/config/.env | cut -d= -f2)
    PORTHEX=$(printf "%04x" "$PORT")

    # figure out if something is listening to that port and give it some time to stop running
    # keep killing the wait the app while waiting for the port
    for i in {1..100}; do
        pkill -f 'python3 /opt/adsb.*/adsb-setup/waiting-app.py' || true
        sleep 0.1
        if ! grep /proc/net/tcp -F -e ": 00000000:${PORTHEX}" -qs; then
            return
        fi
    done
    # let's complain loudly once we've been unsuccessful for 10 seconds
    echo "$(date -u +"%FT%T.%3NZ") FATAL: There's still something running on port $PORT but not waiting anymore"
    netstat -tlpn
}

# browser caching helper script (will only do anything if /opt/adsb/.cachebust_done doesn't exist)
bash /opt/adsb/scripts/cachebust.sh

# hack around dietpi-software app install issue
if [ -d /boot/dietpi ]; then
    if ! python3 -c "import cryptography" &>/dev/null ; then
        # we are running on DietPi and don't have the cryptography module. Let's install it.
        pip3 install -U cryptography &>/dev/null || true
    fi
fi

# if the waiting app is running, stop it
kill_wait_app

ACTION="update to"
if [[ -f "/opt/adsb/finish-update.done" ]]; then
    # so we have completed one of the 'post 0.15' updates already.
    # let's see if the version changed (i.e. if this is another new update)
    # if not, then we ran this script already and can exit
    if cmp /opt/adsb/finish-update.done /opt/adsb/adsb.im.version > /dev/null 2>&1; then
        echo "$(date -u +"%FT%T.%3NZ") adsb-setup: pre-start.sh done"
        exit 0
    fi
else
    ACTION="initial install of"
    if ! [[ -f /opt/adsb/adsb.im.previous-version ]]; then
        echo "unknown-install" > /opt/adsb/adsb.im.previous-version
    fi
fi

# if we updated from a fairly old version, the feeder-update script will have written
# the new version into /etc, not /opt/adsb - if that's the case, simply move it
[[ -f /etc/adsb.im.version && ! -f /opt/adsb/adsb.im.version ]] && mv -f /etc/adsb.im.version /opt/adsb/adsb.im.version

NEW_VERSION=$(</opt/adsb/adsb.im.version)
echo "$(date -u +"%FT%T.%3NZ") final housekeeping for the $ACTION $NEW_VERSION" >> /run/adsb-feeder-image.log

# remove any left-over apps and files from previous versions
USR_BIN_APPS=('docker-compose-start' 'docker-compose-adsb' 'docker-update-adsb-im' \
              'nightly-update-adsb-im' 'secure-image' 'identify-airspt' 'feeder-update')

for app in "${USR_BIN_APPS[@]}"; do
    [[ -f "/usr/bin/$app" ]] || continue
    [[ -f "/opt/adsb/$app" ]] && rm -f "/usr/bin/$app"
done

[[ -f /etc/adsb.im.version ]] && rm -f /etc/adsb.im.version

# make sure that we have a .env file so the setup app will start
# first make sure we have an /opt/adsb/config directory (or a link to one)
# once we have those two things in place, the setup app will successfully
# start and finish the rest of the work
[[ -d /opt/adsb/config ]] || mkdir -p /opt/adsb/config
cd /opt/adsb/config
if [ ! -f .env ] ; then
    cp /opt/adsb/docker.image.versions .env
    echo "_ADSBIM_BASE_VERSION=$(cat /opt/adsb/adsb.im.version)" >> .env
    echo "_ADSBIM_CONTAINER_VERSION=$(cat /opt/adsb/adsb.im.version)" >> .env
fi
if [ ! -f config.json ] ; then
    bash /opt/adsb/create-json-from-env.sh
fi

# Restore RadarVirtuel station data files from config.json if the volume data is missing
# (covers the case where a user restores a config backup to a new system)
if [ -f /opt/adsb/config/config.json ] && command -v jq &>/dev/null; then
    _restore_rv_data() {
        local idx="$1" data_dir="$2"
        [ -f "$data_dir/station_uid.txt" ] && return  # already present
        local uid id
        uid=$(jq -r --argjson idx "$idx" '(.FEEDER_RV_STATION_UID // [])[$idx] // ""' /opt/adsb/config/config.json)
        id=$(jq  -r --argjson idx "$idx" '(.FEEDER_RV_STATION_ID  // [])[$idx] // ""' /opt/adsb/config/config.json)
        if [ -n "$uid" ] || [ -n "$id" ]; then
            mkdir -p "$data_dir"
            [ -n "$uid" ] && printf '%s' "$uid" > "$data_dir/station_uid.txt"
            [ -n "$id"  ] && printf '%s' "$id"  > "$data_dir/station_id.txt"
            echo "$(date -u +"%FT%T.%3NZ") adsb-setup: restored RadarVirtuel station data (index $idx) from config.json"
        fi
    }

    _restore_rv_data 0 /opt/adsb/config/rv_data

    # Restore stage2 entries (indices 1, 2, ...) if any are stored in config.json
    _rv_len=$(jq '(.FEEDER_RV_STATION_UID // []) | length' /opt/adsb/config/config.json)
    for (( _rv_idx=1; _rv_idx<_rv_len; _rv_idx++ )); do
        _restore_rv_data "$_rv_idx" "/opt/adsb/config/rv_data_$_rv_idx"
    done
    unset -f _restore_rv_data
    unset _rv_len _rv_idx
fi

# remember that we handled the housekeeping for this version
cp /opt/adsb/adsb.im.version /opt/adsb/finish-update.done

echo "$(date -u +"%FT%T.%3NZ") adsb-setup: pre-start.sh done"

# Adding Aggregators to adsb-feeder-image

## How to use this document with an LLM

Paste this file into your LLM session along with the aggregator's details:

- Aggregator name and website URL
- Feed type: ADS-B, ACARS/VDL2/HFDL, or AIS
- Credentials required: none, feeder key only, station ID + feeder key, UDP port, or other
- Feed endpoint(s): host:port and protocol (TCP or UDP)
- Privacy policy URL (or "none")
- Any relevant notes (US-only, requires account, etc.)

Then ask: "Using ADDING_AGGREGATORS.md, add `<name>` as a `<type>` aggregator."

The LLM should read the relevant section below, then read the actual source files
to find the right insertion points before making changes. File paths are given
relative to the repo root.

---

## Repository layout (relevant files)

```
src/modules/adsb-feeder/filesystem/root/opt/adsb/
  adsb-setup/
    utils/data.py              # all Env variable definitions; NetConfig list for ADS-B
    app.py                     # update() logic: credential clearing, feed string assembly
    templates/aggregators.html # Jinja2 UI template for the data-sharing page
  shipfeeder.yml               # docker-shipfeeder container env vars (AIS only)
  scripts/search-replace.py    # sanitize_vars list (redacts sensitive data from bug reports)
README.md                      # aggregator lists (human-readable)
release-notes.md               # changelog
```

---

## 1. ADS-B aggregators

ADS-B aggregators are handled almost entirely by a single `NetConfig` entry.
The ultrafeeder container reads the generated feed strings automatically.

### 1.1 Add a NetConfig entry

File: `src/modules/adsb-feeder/filesystem/root/opt/adsb/adsb-setup/utils/data.py`

Find `netconfigs_list = [` and add a new `NetConfig(...)` block. Insert it at an
appropriate `ordinal` (existing entries use ordinals 0–230+; pick a value that
fits the alphabetical display order). The list is iterated by ordinal for display.

```python
NetConfig(
    identifier="shortname",          # lowercase, no spaces; used as HTML id and dict key
    name="Display Name",             # shown in the UI
    website="https://example.com/",  # link on the aggregator's name
    links=["https://example.com/myfeed"],  # status/verification URL(s); [] if none
    ordinal=NNN,                     # integer; controls display order
    adsb_config="adsb,feed.example.com,30004,beast_reduce_plus_out",
    mlat_config="mlat,feed.example.com,31090",  # "" if no MLAT
    policy="https://example.com/privacy",       # "" if no privacy policy
),
```

The `adsb_config` format is `adsb,<host>,<port>,<format>`.
Common format: `beast_reduce_plus_out` (most aggregators). Some use `beast_out`.
The `mlat_config` format is `mlat,<host>,<port>`.

No changes to `app.py` or `aggregators.html` are needed for simple ADS-B
aggregators — they are rendered automatically via the `netconfigs` loop in
the template and the `ultrafeeder_agg_entry` macro.

### 1.2 Update README and release-notes

File: `README.md`
Add the aggregator name and website to the ADS-B community or commercial section,
maintaining alphabetical order within the section.

File: `release-notes.md`
Add a one-line entry at the top of the current release block:
```
- aggregators: add <Name>
```

---

## 2. ACARS / VDL2 / HFDL aggregators

ACARS aggregators are always keyless checkboxes (no credential input needed in
the UI). Feed routing is handled entirely in `app.py` by appending to semicolon-
separated feed strings, which the acars-router container reads.

### 2.1 Add an Env entry

File: `src/modules/adsb-feeder/filesystem/root/opt/adsb/adsb-setup/utils/data.py`

Find the block of `FEED_ACARS_*` entries (search for `FEED_ACARS_AIRFRAMES`) and
add a new entry. Keep alphabetical order within the block.

```python
Env("FEED_ACARS_SHORTNAME", default=[False], tags=["feed_acars_shortname", "is_enabled"]),
```

### 2.2 Add feed string logic in app.py

File: `src/modules/adsb-feeder/filesystem/root/opt/adsb/adsb-setup/app.py`

Find the block that builds `feed_acars_udp`, `feed_vdl2_udp`, etc. (search for
`feed_acars_udp = "acarshub:5550;"`). Add a new `if` block after the existing
per-aggregator blocks, before the `acars_extra_feeds` loop.

```python
if self._d.list_is_enabled("feed_acars_shortname", 0):
    feed_acars_udp += "feed.example.com:5550;"   # ACARS JSON UDP
    feed_vdl2_udp  += "feed.example.com:5552;"   # VDL2 JSON UDP (if supported)
    # feed_acars_tcp += "feed.example.com:5550;"  # use tcp variant if TCP
    # feed_hfdl_udp  += "feed.example.com:5556;"  # add if HFDL is also supported
```

Port conventions observed across aggregators:
- ACARS UDP: 5550, ACARS TCP: 5550
- VDL2 UDP: 5552–5555, VDL2 TCP: 5552–5553
- HFDL UDP: 5556, HFDL TCP: 5551 or 5556

Use whatever host:port the aggregator's documentation specifies.

### 2.3 Add a checkbox in aggregators.html

File: `src/modules/adsb-feeder/filesystem/root/opt/adsb/adsb-setup/templates/aggregators.html`

Find the ACARS section (search for `<!-- ACARS section -->`). Add a new
`<div class="col-12 form-check">` block before the closing `<hr>` tag,
keeping alphabetical order.

```html
<div class="col-12 form-check">
  <input type="checkbox" class="form-check-input me-1" name="feed_acars_shortname--is_enabled"
         id="feed_acars_shortname--is_enabled" {{ nonadsb_enabled("feed_acars_shortname", m) }} />
  <label class="mx-1 w-auto" for="feed_acars_shortname--is_enabled">
    <a href="https://example.com/">Name</a> short description.
    No account or registration needed.           <!-- or describe what IS needed -->
    See their <a href="https://example.com/privacy">privacy policy</a>.
  </label>
</div>
```

No entry in `box_fields` or any JS handler is needed for ACARS aggregators —
they have no credential inputs.

### 2.4 Update README and release-notes

File: `README.md`
Add to the `For ACARS / VDL2 / HFDL the image currently supports` list.

File: `release-notes.md`
```
- ACARS: add <Name> as ACARS / VDL2 aggregator
```
(Adjust "/ VDL2 / HFDL" to match what the aggregator actually accepts.)

---

## 3. AIS aggregators

AIS aggregators feed the `docker-shipfeeder` container (`ghcr.io/sdr-enthusiasts/docker-shipfeeder`).
The shipfeeder reads its configuration from environment variables passed via `shipfeeder.yml`.

There are several sub-patterns depending on what credentials (if any) are required.

### 3.0 Choose the right sub-pattern

| Credentials needed | Sub-pattern |
|---|---|
| None (auto-enabled by toggle) | 3.A |
| UDP port number (assigned by aggregator, user enters it) | 3.B |
| Single feeder key (user enters) | 3.C |
| Station ID + feeder key pair (both required) | 3.D |
| Auto-derived value (no user input) | 3.E |

### 3.1 Add Env entries (all sub-patterns)

File: `src/modules/adsb-feeder/filesystem/root/opt/adsb/adsb-setup/utils/data.py`

Find the block of `AIS_FEED_*` entries (search for `AIS_FEED_ARKSIGNAL`). Add the
toggle Env, keeping alphabetical order:

```python
Env("AIS_FEED_SHORTNAME", default=[False], tags=["ais_feed_shortname", "is_enabled"]),
```

If credentials are required, also add credential Envs after the credential block
(search for `AIS_ARKSIGNAL_FEEDER_KEY` to find the credential Env block):

```python
# feeder key only:
Env("AIS_SHORTNAME_FEEDER_KEY", default=[""], tags=["ais_shortname_feeder_key"]),

# station ID + feeder key:
Env("AIS_SHORTNAME_STATION_ID", default=[""], tags=["ais_shortname_station_id"]),
Env("AIS_SHORTNAME_FEEDER_KEY", default=[""], tags=["ais_shortname_feeder_key"]),

# UDP port (assigned by aggregator, user enters it):
Env("AIS_SHORTNAME_UDP_PORT", default=[""], tags=["ais_shortname_udp_port"]),
```

The `default` for the toggle is `[False]` (list-type Env, index 0 = main feeder).
The `default` for credentials is `[""]`.

### 3.2 Add a line in shipfeeder.yml

File: `src/modules/adsb-feeder/filesystem/root/opt/adsb/shipfeeder.yml`

Under the `environment:` section, in the aggregators block (after the `# aggregrators-related parameters` comment), add a line mapping the container's expected env var to the feeder's Env variable. Keep alphabetical order by container var name.

```yaml
# no credentials:
- SHORTNAME_ENABLED=${AIS_FEED_SHORTNAME}   # only if container uses an on/off flag

# feeder key:
- SHORTNAME_FEEDER_KEY=${AIS_SHORTNAME_FEEDER_KEY}

# station ID + feeder key:
- SHORTNAME_STATION_ID=${AIS_SHORTNAME_STATION_ID}
- SHORTNAME_FEEDER_KEY=${AIS_SHORTNAME_FEEDER_KEY}

# UDP port:
- SHORTNAME_UDP_PORT=${AIS_SHORTNAME_UDP_PORT}
```

Important: check the docker-shipfeeder container documentation for the exact
environment variable names it expects. The container's var name on the left of `=`
must match exactly.

For aggregators with no credentials, docker-shipfeeder typically enables the feed
when a feeder key or port is non-empty. Set the Env to the feeder key (see 3.C) or
pass a static value if the aggregator is always-on with no config needed.

Some aggregators use a specially structured `sharedata` or `udp_port` Env pattern
rather than a boolean toggle — look at how existing entries like `AISCOMMONS_SHAREDATA`
or `OPENWATERS_SHAREDATA` work if the aggregator uses a similar approach.

### 3.3 Add credential clearing in app.py (all sub-patterns with credentials)

File: `src/modules/adsb-feeder/filesystem/root/opt/adsb/adsb-setup/app.py`

There are two locations for clearing credentials. Choose based on the credential type:

**Inside the `if self._d.is_enabled("run_shipfeeder"):` block** (search for
`# unset the ports to disable some AIS feeds if necessary`):
Use this for most credentials — feeder keys, ports, station IDs. Credentials are
only cleared here when the shipfeeder is running (which is correct for most cases).

```python
if not self._d.env_by_tags("ais_feed_shortname").list_get(0):
    self._d.env_by_tags("ais_shortname_feeder_key").list_set(0, "")
    # also clear station_id if present:
    self._d.env_by_tags("ais_shortname_station_id").list_set(0, "")
```

**Outside `run_shipfeeder`** (search for `# not under run_shipfeeder: turning these
feeds off must clear their values`):
Use this only for credentials that must be cleared even when shipfeeder is not yet
running (e.g., because the credential could be used to identify the user even
before AIS is configured). Currently only UlsterRadar AIS uses this pattern.

For port-based aggregators (sub-pattern 3.B), set the port to `""` to disable:
```python
if not self._d.env_by_tags("ais_feed_shortname").list_get(0):
    self._d.env_by_tags("ais_shortname_udp_port").list_set(0, "")
else:
    self._d.env_by_tags("ais_shortname_udp_port").list_set(0, "1234")  # fixed port
```

### 3.4 Add UI in aggregators.html

File: `src/modules/adsb-feeder/filesystem/root/opt/adsb/adsb-setup/templates/aggregators.html`

Find the AIS section (search for `<!-- AIS section -->`). Add within the community
sub-section (before the commercial section), maintaining alphabetical order.

**Sub-pattern 3.A — no credentials:**
```html
<!-- ShortName -->
<div class="col-12 form-check">
  <input type="checkbox" class="form-check-input me-1" name="ais_feed_shortname--is_enabled"
         id="ais_feed_shortname--is_enabled" {{ nonadsb_enabled("ais_feed_shortname", m) }} />
  <label class="mx-1 w-auto" for="ais_feed_shortname--is_enabled">
    <a href="https://example.com/">Name</a> short description. No sign-up needed.
  </label>
</div>
```

**Sub-pattern 3.C — single feeder key (uses box_fields JS):**
```html
<!-- ShortName -->
<div class="col-12 form-check">
  <input type="checkbox" class="form-check-input me-1" name="ais_feed_shortname--is_enabled"
         id="ais_feed_shortname--is_enabled" {{ nonadsb_enabled("ais_feed_shortname", m) }} />
  <label class="mx-1 w-auto" for="ais_feed_shortname--is_enabled">
    <a href="https://example.com/">Name</a> short description. Get a feeder key by
    <a href="https://example.com/register">registering your station</a>.
    <div class="form-group" id="SHORTNAME_FIELDS">
      <label for="ais_shortname_feeder_key">Name Feeder Key</label>
      <input type="text" id="ais_shortname_feeder_key" name="ais_shortname_feeder_key"
             class="form-control w-75"
             placeholder="Name Feeder Key"
             value="{{ list_value_by_tags('ais_shortname_feeder_key',m) }}" />
    </div>
  </label>
</div>
```

Then add to the `box_fields` JS array (search for `const box_fields = [`):
```javascript
["ais_feed_shortname--is_enabled", "SHORTNAME_FIELDS", ["ais_shortname_feeder_key"]],
```

**Sub-pattern 3.D — station ID + feeder key (both required; uses custom JS):**
```html
<!-- ShortName -->
<div class="col-12 form-check">
  <input type="checkbox" class="form-check-input me-1" name="ais_feed_shortname--is_enabled"
         id="ais_feed_shortname--is_enabled" {{ nonadsb_enabled("ais_feed_shortname", m) }} />
  <label class="mx-1 w-auto" for="ais_feed_shortname--is_enabled">
    <a href="https://example.com/">Name</a> short description. Both station ID and feeder key are required.
    <div class="form-group" id="SHORTNAME_FIELDS">
      <label for="ais_shortname_station_id">Station ID and Feeder Key</label>
      <input type="text" id="ais_shortname_station_id" name="ais_shortname_station_id"
             class="form-control w-75"
             placeholder="Station ID"
             value="{{ list_value_by_tags('ais_shortname_station_id',m) }}" />
      <input type="text" id="ais_shortname_feeder_key" name="ais_shortname_feeder_key"
             class="form-control w-75"
             placeholder="Feeder Key"
             value="{{ list_value_by_tags('ais_shortname_feeder_key',m) }}" />
    </div>
  </label>
</div>
```

Add a custom JS handler (before the closing `</script>` tag) instead of using
`box_fields` (box_fields only supports a single required state for all inputs):
```javascript
function shortname_update() {
  let enabled = $(document.getElementById("ais_feed_shortname--is_enabled")).prop("checked");
  $(document.getElementById("SHORTNAME_FIELDS")).toggle(enabled);
  for (const input_field of ["ais_shortname_station_id", "ais_shortname_feeder_key"]) {
    $(document.getElementById(input_field)).prop("required", enabled).prop("disabled", !enabled);
  }
}
$(document.getElementById("ais_feed_shortname--is_enabled")).on("click", shortname_update);
shortname_update();
```

**Sub-pattern 3.B — UDP port (uses box_fields):**
Same HTML structure as 3.C, but the input is for a port number. Add to `box_fields`
with the port input id listed (box_fields marks it `required` when checked). The
port typically maps to `ais_shortname_udp_port`.

### 3.5 Update README and release-notes

File: `README.md`
Add to the `For AIS, the image currently supports these community aggregators` list,
maintaining alphabetical order. Example: `- [Name](https://example.com/)`.

File: `release-notes.md`
```
- AIS: add <Name>
```

---

## 4. Privacy and sanitization

File: `src/modules/adsb-feeder/filesystem/root/opt/adsb/scripts/search-replace.py`

The `sanitize_vars` list in this file controls what gets redacted from bug reports.

**Add to `sanitize_vars` when:**
- The value is an authentication secret: feeder key, password, API key, sharing key
- The value is personal data used as an identifier: email address as a station ID,
  account username used as an ID (e.g., SDRmap username)
- An auto-generated UUID that uniquely identifies the feeder

**Do NOT add to `sanitize_vars`:**
- UDP/TCP port numbers (not sensitive)
- Station IDs derived from the site name or closest airport ICAO code
- Boolean flags or display names

Add the Env variable name (the Python string, not the tag) to the list:
```python
"AIS_SHORTNAME_FEEDER_KEY",
"AIS_SHORTNAME_STATION_ID",   # only if it's personal data (email, account ID)
```

---

## 5. Naming conventions

| Thing | Convention | Example |
|---|---|---|
| ADS-B `identifier` | lowercase, no spaces, may contain `.` or `-` | `"map.flights"`, `"ulsterradar"` |
| ACARS Env name | `FEED_ACARS_SHORTNAME` | `FEED_ACARS_SQUAWK` |
| ACARS tag | `feed_acars_shortname` | `feed_acars_squawk` |
| AIS toggle Env | `AIS_FEED_SHORTNAME` | `AIS_FEED_GANGWAY` |
| AIS toggle tag | `ais_feed_shortname` | `ais_feed_gangway` |
| AIS feeder key Env | `AIS_SHORTNAME_FEEDER_KEY` | `AIS_GANGWAY_FEEDER_KEY` |
| AIS feeder key tag | `ais_shortname_feeder_key` | `ais_gangway_feeder_key` |
| AIS station ID Env | `AIS_SHORTNAME_STATION_ID` | `AIS_PELYR_STATION_ID` |
| HTML input id/name | same as tag | `ais_gangway_feeder_key` |
| HTML div id | `SHORTNAME_FIELDS` | `GANGWAY_FIELDS` |
| checkbox name/id | `ais_feed_shortname--is_enabled` | `ais_feed_gangway--is_enabled` |

---

## 6. Checklist

### ADS-B
- [ ] `NetConfig` entry added to `netconfigs_list` in `data.py`
- [ ] README ADS-B list updated
- [ ] `release-notes.md` updated

### ACARS/VDL2/HFDL
- [ ] `FEED_ACARS_*` Env added to `data.py`
- [ ] Feed string logic added in `app.py`
- [ ] Checkbox added in `aggregators.html` ACARS section
- [ ] README ACARS list updated
- [ ] `release-notes.md` updated

### AIS
- [ ] `AIS_FEED_*` toggle Env added to `data.py`
- [ ] Credential Env(s) added to `data.py` (if needed)
- [ ] Line(s) added to `shipfeeder.yml`
- [ ] Credential clearing added in `app.py` (if credentials exist)
- [ ] Checkbox (and credential inputs) added in `aggregators.html` AIS section
- [ ] `box_fields` entry or custom JS handler added (if credential inputs added)
- [ ] `sanitize_vars` updated in `search-replace.py` (if credentials are sensitive)
- [ ] README AIS list updated
- [ ] `release-notes.md` updated

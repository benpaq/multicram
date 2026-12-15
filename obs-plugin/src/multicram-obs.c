/*
Multicram for OBS
Copyright (C) 2026 armeniabot

This program is free software; you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation; either version 2 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License along
with this program. If not, see <https://www.gnu.org/licenses/>
*/

/*
 * The Multicram app talks to this plugin through obs-websocket "vendor requests"
 * (vendor name "multicram"), on the connection it already has. Requests:
 *
 *   version      -> {protocol, plugin_version, obs_version}
 *   set_mono     {inputName, mono}                -> {ok, mono}
 *   get_mono     {inputName}                      -> {ok, mono}
 *   rec_start    {path, video_encoders[], video_settings{}, audio_bitrate, tracks[], at_epoch_ms?}
 *                                                 -> {ok, error, encoder}
 *   rec_stop                                      -> {ok}
 *   rec_status                                    -> {active, scheduled, path, first_frame_epoch_ms,
 *                                                     frames, dropped, last_error, last_file}
 *   set_status   {app_path, title, detail, color, actions[{id,label,primary}]}  (feeds the dock)
 *
 * Events it sends: "hotkey" {action} and "action" {id} (dock buttons).
 */

#include <obs-module.h>
#include <obs-frontend-api.h>
#include <util/platform.h>
#include <util/threading.h>
#include <util/bmem.h>
#include <util/dstr.h>
#include <plugin-support.h>
#include "obs-websocket-api.h"

#ifdef _WIN32
#include <windows.h>
#else
#include <time.h>
#endif

OBS_DECLARE_MODULE()
OBS_MODULE_USE_DEFAULT_LOCALE(PLUGIN_NAME, "en-US")

#define MULTICRAM_PROTOCOL 1

/* in dock.cpp */
void multicram_dock_create(void);
void multicram_dock_set_status(const char *json);
void multicram_emit_action(const char *id);

static obs_websocket_vendor vendor = NULL;

/* -------------------------------------------------------------- clocks */

/* Wall-clock time in ns since 1970, the same clock Python's time.time() reads. */
static uint64_t wall_ns(void)
{
#ifdef _WIN32
	FILETIME ft;
	GetSystemTimePreciseAsFileTime(&ft);
	uint64_t t = ((uint64_t)ft.dwHighDateTime << 32) | (uint64_t)ft.dwLowDateTime;
	return (t - 116444736000000000ULL) * 100ULL;
#else
	struct timespec ts;
	clock_gettime(CLOCK_REALTIME, &ts);
	return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
#endif
}

/* -------------------------------------------------------------- recording */

struct rec_state {
	pthread_mutex_t mutex;
	obs_output_t *output;
	obs_encoder_t *venc;
	obs_encoder_t *aenc[6];
	size_t naenc;
	char *path;
	char *last_file;
	char *last_error;
	char *encoder_id;
	volatile bool active;
	volatile bool scheduled;
	volatile bool cancel;
	bool have_first;
	double first_frame_epoch_ms;
	uint64_t start_at_ns;
	pthread_t thread;
	bool thread_valid;
};

static struct rec_state rec;

static void set_str(char **dst, const char *src)
{
	bfree(*dst);
	*dst = src ? bstrdup(src) : NULL;
}

/* Runs for every packet sent to the muxer. The first video packet is the first frame in the
 * file; its composition time is when OBS rendered that frame (os_gettime_ns clock). */
static void packet_cb(obs_output_t *output, struct encoder_packet *pkt, struct encoder_packet_time *pkt_time,
		      void *param)
{
	UNUSED_PARAMETER(output);
	UNUSED_PARAMETER(param);
	if (rec.have_first || !pkt || pkt->type != OBS_ENCODER_VIDEO)
		return;
	uint64_t frame_mono = pkt_time && pkt_time->cts ? pkt_time->cts : (uint64_t)pkt->sys_dts_usec * 1000ULL;
	uint64_t now_mono = os_gettime_ns();
	uint64_t now_wall = wall_ns();
	double epoch_ns = (double)now_wall - ((double)now_mono - (double)frame_mono);
	pthread_mutex_lock(&rec.mutex);
	rec.first_frame_epoch_ms = epoch_ns / 1e6;
	rec.have_first = true;
	pthread_mutex_unlock(&rec.mutex);
}

static void on_output_start(void *data, calldata_t *cd)
{
	UNUSED_PARAMETER(data);
	UNUSED_PARAMETER(cd);
	rec.active = true;
	obs_log(LOG_INFO, "recording started: %s", rec.path ? rec.path : "");
}

static void on_output_stop(void *data, calldata_t *cd)
{
	UNUSED_PARAMETER(data);
	long long code = calldata_int(cd, "code");
	pthread_mutex_lock(&rec.mutex);
	rec.active = false;
	if (code != OBS_OUTPUT_SUCCESS) {
		const char *err = rec.output ? obs_output_get_last_error(rec.output) : NULL;
		struct dstr msg = {0};
		dstr_printf(&msg, "recording stopped with an error (code %lld)%s%s", code, err ? ": " : "",
			    err ? err : "");
		set_str(&rec.last_error, msg.array);
		dstr_free(&msg);
	}
	set_str(&rec.last_file, rec.path);
	pthread_mutex_unlock(&rec.mutex);
	obs_log(LOG_INFO, "recording stopped (code %lld)", code);
}

/* Must be called without the output running. */
static void rec_release_all(void)
{
	if (rec.output) {
		signal_handler_t *sh = obs_output_get_signal_handler(rec.output);
		signal_handler_disconnect(sh, "start", on_output_start, NULL);
		signal_handler_disconnect(sh, "stop", on_output_stop, NULL);
		obs_output_remove_packet_callback(rec.output, packet_cb, NULL);
		obs_output_release(rec.output);
		rec.output = NULL;
	}
	if (rec.venc) {
		obs_encoder_release(rec.venc);
		rec.venc = NULL;
	}
	for (size_t i = 0; i < rec.naenc; i++)
		obs_encoder_release(rec.aenc[i]);
	rec.naenc = 0;
}

static bool encoder_registered(const char *id)
{
	const char *t;
	for (size_t i = 0; obs_enum_encoder_types(i, &t); i++)
		if (strcmp(t, id) == 0)
			return true;
	return false;
}

static void *start_thread(void *arg)
{
	UNUSED_PARAMETER(arg);
	os_set_thread_name("multicram-rec-start");
	/* sleep most of the wait, then spin the last stretch: Windows sleeps are coarse */
	for (;;) {
		if (rec.cancel)
			break;
		uint64_t now = wall_ns();
		if (now >= rec.start_at_ns)
			break;
		uint64_t left = rec.start_at_ns - now;
		if (left > 40000000ULL)
			os_sleep_ms((uint32_t)((left - 30000000ULL) / 1000000ULL));
	}
	if (!rec.cancel && rec.output) {
		if (!obs_output_start(rec.output)) {
			const char *err = obs_output_get_last_error(rec.output);
			pthread_mutex_lock(&rec.mutex);
			set_str(&rec.last_error, err && *err ? err : "OBS couldn't start the recording");
			pthread_mutex_unlock(&rec.mutex);
			obs_log(LOG_WARNING, "recording failed to start: %s", err ? err : "");
		}
	}
	rec.scheduled = false;
	return NULL;
}

static void join_start_thread(void)
{
	if (rec.thread_valid) {
		pthread_join(rec.thread, NULL);
		rec.thread_valid = false;
	}
}

static void req_rec_start(obs_data_t *req, obs_data_t *res, void *priv)
{
	UNUSED_PARAMETER(priv);
	if (rec.active || rec.scheduled) {
		obs_data_set_bool(res, "ok", false);
		obs_data_set_string(res, "error", "Multicram is already recording");
		return;
	}
	join_start_thread();
	rec_release_all();

	const char *path = obs_data_get_string(req, "path");
	if (!path || !*path) {
		obs_data_set_bool(res, "ok", false);
		obs_data_set_string(res, "error", "no file path given");
		return;
	}

	/* first video encoder that this OBS actually has */
	const char *enc_id = NULL;
	obs_data_array_t *ids = obs_data_get_array(req, "video_encoders");
	size_t nids = obs_data_array_count(ids);
	for (size_t i = 0; i < nids && !enc_id; i++) {
		obs_data_t *it = obs_data_array_item(ids, i);
		const char *id = obs_data_get_string(it, "id");
		if (id && encoder_registered(id))
			enc_id = bstrdup(id);
		obs_data_release(it);
	}
	obs_data_array_release(ids);
	if (!enc_id) {
		obs_data_set_bool(res, "ok", false);
		obs_data_set_string(res, "error", "none of the requested video encoders is available in this OBS");
		return;
	}

	obs_data_t *vs = obs_data_get_obj(req, "video_settings");
	rec.venc = obs_video_encoder_create(enc_id, "Multicram video", vs, NULL);
	obs_data_release(vs);
	if (!rec.venc) {
		obs_data_set_bool(res, "ok", false);
		obs_data_set_string(res, "error", "OBS couldn't create the video encoder");
		bfree((void *)enc_id);
		return;
	}
	obs_encoder_set_video(rec.venc, obs_get_video());

	long long bitrate = obs_data_get_int(req, "audio_bitrate");
	if (bitrate <= 0)
		bitrate = 192;
	obs_data_array_t *tracks = obs_data_get_array(req, "tracks");
	size_t ntracks = obs_data_array_count(tracks);
	if (ntracks == 0 || ntracks > 6)
		ntracks = 0;
	for (size_t i = 0; i < (ntracks ? ntracks : 2); i++) {
		size_t mixer = i;
		if (ntracks) {
			obs_data_t *it = obs_data_array_item(tracks, i);
			mixer = (size_t)obs_data_get_int(it, "mixer");
			obs_data_release(it);
		}
		obs_data_t *as = obs_data_create();
		obs_data_set_int(as, "bitrate", bitrate);
		struct dstr name = {0};
		dstr_printf(&name, "Multicram audio %d", (int)mixer + 1);
		obs_encoder_t *a = obs_audio_encoder_create("ffmpeg_aac", name.array, as, mixer, NULL);
		dstr_free(&name);
		obs_data_release(as);
		if (a) {
			obs_encoder_set_audio(a, obs_get_audio());
			rec.aenc[rec.naenc++] = a;
		}
	}
	obs_data_array_release(tracks);

	obs_data_t *os = obs_data_create();
	obs_data_set_string(os, "path", path);
	rec.output = obs_output_create("ffmpeg_muxer", "Multicram recording", os, NULL);
	obs_data_release(os);
	if (!rec.output) {
		rec_release_all();
		obs_data_set_bool(res, "ok", false);
		obs_data_set_string(res, "error", "OBS couldn't create the recording output");
		bfree((void *)enc_id);
		return;
	}
	obs_output_set_video_encoder(rec.output, rec.venc);
	for (size_t i = 0; i < rec.naenc; i++)
		obs_output_set_audio_encoder(rec.output, rec.aenc[i], i);
	signal_handler_t *sh = obs_output_get_signal_handler(rec.output);
	signal_handler_connect(sh, "start", on_output_start, NULL);
	signal_handler_connect(sh, "stop", on_output_stop, NULL);
	obs_output_add_packet_callback(rec.output, packet_cb, NULL);

	pthread_mutex_lock(&rec.mutex);
	set_str(&rec.path, path);
	set_str(&rec.last_error, NULL);
	set_str(&rec.encoder_id, enc_id);
	rec.have_first = false;
	rec.first_frame_epoch_ms = 0;
	pthread_mutex_unlock(&rec.mutex);

	double at_ms = obs_data_get_double(req, "at_epoch_ms");
	rec.cancel = false;
	rec.start_at_ns = at_ms > 0 ? (uint64_t)(at_ms * 1e6) : wall_ns();
	rec.scheduled = true;
	rec.thread_valid = pthread_create(&rec.thread, NULL, start_thread, NULL) == 0;
	if (!rec.thread_valid) {
		rec.scheduled = false;
		obs_data_set_bool(res, "ok", false);
		obs_data_set_string(res, "error", "couldn't schedule the start");
		bfree((void *)enc_id);
		return;
	}
	obs_data_set_bool(res, "ok", true);
	obs_data_set_string(res, "encoder", enc_id);
	bfree((void *)enc_id);
}

static void req_rec_stop(obs_data_t *req, obs_data_t *res, void *priv)
{
	UNUSED_PARAMETER(req);
	UNUSED_PARAMETER(priv);
	if (rec.scheduled) {
		rec.cancel = true;
		join_start_thread();
	}
	if (rec.output && rec.active)
		obs_output_stop(rec.output);
	obs_data_set_bool(res, "ok", true);
}

static void req_rec_status(obs_data_t *req, obs_data_t *res, void *priv)
{
	UNUSED_PARAMETER(req);
	UNUSED_PARAMETER(priv);
	pthread_mutex_lock(&rec.mutex);
	obs_data_set_bool(res, "active", rec.active);
	obs_data_set_bool(res, "scheduled", rec.scheduled);
	obs_data_set_string(res, "path", rec.path ? rec.path : "");
	obs_data_set_string(res, "last_file", rec.last_file ? rec.last_file : "");
	obs_data_set_string(res, "last_error", rec.last_error ? rec.last_error : "");
	obs_data_set_string(res, "encoder", rec.encoder_id ? rec.encoder_id : "");
	if (rec.have_first)
		obs_data_set_double(res, "first_frame_epoch_ms", rec.first_frame_epoch_ms);
	if (rec.output) {
		obs_data_set_int(res, "frames", obs_output_get_total_frames(rec.output));
		obs_data_set_int(res, "dropped", obs_output_get_frames_dropped(rec.output));
	}
	pthread_mutex_unlock(&rec.mutex);
}

/* -------------------------------------------------------------- mono */

static void req_set_mono(obs_data_t *req, obs_data_t *res, void *priv)
{
	UNUSED_PARAMETER(priv);
	obs_source_t *src = obs_get_source_by_name(obs_data_get_string(req, "inputName"));
	if (!src) {
		obs_data_set_bool(res, "ok", false);
		obs_data_set_string(res, "error", "no source with that name");
		return;
	}
	uint32_t flags = obs_source_get_flags(src);
	if (obs_data_get_bool(req, "mono"))
		flags |= OBS_SOURCE_FLAG_FORCE_MONO;
	else
		flags &= ~(uint32_t)OBS_SOURCE_FLAG_FORCE_MONO;
	obs_source_set_flags(src, flags);
	obs_data_set_bool(res, "ok", true);
	obs_data_set_bool(res, "mono", (obs_source_get_flags(src) & OBS_SOURCE_FLAG_FORCE_MONO) != 0);
	obs_source_release(src);
}

static void req_get_mono(obs_data_t *req, obs_data_t *res, void *priv)
{
	UNUSED_PARAMETER(priv);
	obs_source_t *src = obs_get_source_by_name(obs_data_get_string(req, "inputName"));
	obs_data_set_bool(res, "ok", src != NULL);
	if (src) {
		obs_data_set_bool(res, "mono", (obs_source_get_flags(src) & OBS_SOURCE_FLAG_FORCE_MONO) != 0);
		obs_source_release(src);
	}
}

/* -------------------------------------------------------------- version, dock */

static void req_version(obs_data_t *req, obs_data_t *res, void *priv)
{
	UNUSED_PARAMETER(req);
	UNUSED_PARAMETER(priv);
	obs_data_set_int(res, "protocol", MULTICRAM_PROTOCOL);
	obs_data_set_string(res, "plugin_version", PLUGIN_VERSION);
	obs_data_set_string(res, "obs_version", obs_get_version_string());
}

static void req_set_status(obs_data_t *req, obs_data_t *res, void *priv)
{
	UNUSED_PARAMETER(priv);
	multicram_dock_set_status(obs_data_get_json(req));
	obs_data_set_bool(res, "ok", true);
}

void multicram_emit_action(const char *id)
{
	if (!vendor)
		return;
	obs_data_t *d = obs_data_create();
	obs_data_set_string(d, "id", id);
	obs_websocket_vendor_emit_event(vendor, "action", d);
	obs_data_release(d);
}

/* -------------------------------------------------------------- hotkeys */

struct mc_hotkey {
	const char *name;
	const char *description;
	const char *action;
	obs_hotkey_id id;
};

static struct mc_hotkey hotkeys[] = {
	{"multicram.show_host", "Multicram: Show me", "show_host", OBS_INVALID_HOTKEY_ID},
	{"multicram.show_guest", "Multicram: Show guest", "show_guest", OBS_INVALID_HOTKEY_ID},
	{"multicram.show_both", "Multicram: Show both", "show_both", OBS_INVALID_HOTKEY_ID},
	{"multicram.show_idle", "Multicram: Show quiet/gameplay layout", "show_idle", OBS_INVALID_HOTKEY_ID},
	{"multicram.auto", "Multicram: Back to automatic switching", "auto", OBS_INVALID_HOTKEY_ID},
	{"multicram.record", "Multicram: Start/stop group recording", "record_toggle", OBS_INVALID_HOTKEY_ID},
};
#define NUM_HOTKEYS (sizeof(hotkeys) / sizeof(hotkeys[0]))

static void hotkey_pressed(void *data, obs_hotkey_id id, obs_hotkey_t *hotkey, bool pressed)
{
	UNUSED_PARAMETER(id);
	UNUSED_PARAMETER(hotkey);
	if (!pressed || !vendor)
		return;
	struct mc_hotkey *hk = data;
	obs_data_t *d = obs_data_create();
	obs_data_set_string(d, "action", hk->action);
	obs_websocket_vendor_emit_event(vendor, "hotkey", d);
	obs_data_release(d);
}

/* OBS doesn't keep frontend hotkey bindings by itself; store them with the scene collection. */
static void save_cb(obs_data_t *save_data, bool saving, void *priv)
{
	UNUSED_PARAMETER(priv);
	if (saving) {
		obs_data_t *obj = obs_data_create();
		for (size_t i = 0; i < NUM_HOTKEYS; i++) {
			obs_data_array_t *a = obs_hotkey_save(hotkeys[i].id);
			obs_data_set_array(obj, hotkeys[i].name, a);
			obs_data_array_release(a);
		}
		obs_data_set_obj(save_data, "multicram-hotkeys", obj);
		obs_data_release(obj);
	} else {
		obs_data_t *obj = obs_data_get_obj(save_data, "multicram-hotkeys");
		for (size_t i = 0; i < NUM_HOTKEYS; i++) {
			obs_data_array_t *a = obj ? obs_data_get_array(obj, hotkeys[i].name) : NULL;
			obs_hotkey_load(hotkeys[i].id, a);
			obs_data_array_release(a);
		}
		obs_data_release(obj);
	}
}

static void frontend_event(enum obs_frontend_event event, void *priv)
{
	UNUSED_PARAMETER(priv);
	if (event == OBS_FRONTEND_EVENT_FINISHED_LOADING)
		multicram_dock_create();
}

/* -------------------------------------------------------------- module */

bool obs_module_load(void)
{
	memset(&rec, 0, sizeof(rec));
	pthread_mutex_init(&rec.mutex, NULL);
	for (size_t i = 0; i < NUM_HOTKEYS; i++)
		hotkeys[i].id =
			obs_hotkey_register_frontend(hotkeys[i].name, hotkeys[i].description, hotkey_pressed, &hotkeys[i]);
	obs_frontend_add_save_callback(save_cb, NULL);
	obs_frontend_add_event_callback(frontend_event, NULL);
	obs_log(LOG_INFO, "loaded (version %s)", PLUGIN_VERSION);
	return true;
}

void obs_module_post_load(void)
{
	vendor = obs_websocket_register_vendor("multicram");
	if (!vendor) {
		obs_log(LOG_WARNING, "obs-websocket isn't available; Multicram can't talk to this plugin");
		return;
	}
	obs_websocket_vendor_register_request(vendor, "version", req_version, NULL);
	obs_websocket_vendor_register_request(vendor, "set_mono", req_set_mono, NULL);
	obs_websocket_vendor_register_request(vendor, "get_mono", req_get_mono, NULL);
	obs_websocket_vendor_register_request(vendor, "rec_start", req_rec_start, NULL);
	obs_websocket_vendor_register_request(vendor, "rec_stop", req_rec_stop, NULL);
	obs_websocket_vendor_register_request(vendor, "rec_status", req_rec_status, NULL);
	obs_websocket_vendor_register_request(vendor, "set_status", req_set_status, NULL);
}

void obs_module_unload(void)
{
	obs_frontend_remove_save_callback(save_cb, NULL);
	obs_frontend_remove_event_callback(frontend_event, NULL);
	for (size_t i = 0; i < NUM_HOTKEYS; i++)
		obs_hotkey_unregister(hotkeys[i].id);
	rec.cancel = true;
	join_start_thread();
	if (rec.output && rec.active)
		obs_output_force_stop(rec.output);
	rec_release_all();
	bfree(rec.path);
	bfree(rec.last_file);
	bfree(rec.last_error);
	bfree(rec.encoder_id);
	pthread_mutex_destroy(&rec.mutex);
	obs_log(LOG_INFO, "unloaded");
}

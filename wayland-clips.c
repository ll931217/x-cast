// Passive clipboard events only. Blood applies the MIME, privacy and
// retention policies before the host requests any bytes from a source.
#define _GNU_SOURCE
#include <stdint.h>
#include <stdlib.h>
#if __has_include(".blood/native/data-control.h")
#include <fcntl.h>
#include <poll.h>
#include <string.h>
#include <unistd.h>
#include <wayland-client.h>
#include ".blood/native/data-control.h"
#include ".blood/native/data-control.c"

typedef struct ext_data_control_offer_v1 Offer;
typedef struct ext_data_control_device_v1 Device;
typedef struct {
    struct wl_display *display;
    struct wl_registry *registry;
    struct wl_seat *seat;
    struct ext_data_control_manager_v1 *manager;
    Device *device;
    Offer *pending, *current;
    int primary, armed, fd, failed;
    uint64_t used, limit;
    char *buffer, *formats, *mime, *offer_formats, *offer_mime;
    size_t size;
} Reader;

static void reset(Reader *r) {
    if (r->fd >= 0) close(r->fd);
    r->fd = -1;
    r->used = 0;
    if (r->current) ext_data_control_offer_v1_destroy(r->current);
    r->current = NULL;
    free(r->offer_formats);
    r->offer_formats = NULL;
    r->offer_mime = NULL;
}

static void mime(void *data, Offer *offer, const char *name) {
    Reader *r = data;
    if (offer != r->pending || !r->formats) return;
    size_t n = strlen(name);
    if (n == 0 || n > 1024 || r->size + n + 2 > 16384 || strpbrk(name, "\r\n")) {
        free(r->formats);
        r->formats = NULL;
        return;
    }
    char *item = r->formats + r->size;
    memcpy(item, name, n);
    item[n] = '\n';
    item[n+1] = 0;
    r->size += n + 1;
    if (!strcasecmp(name, "text/plain;charset=utf-8") ||
        (!r->mime && !strcasecmp(name, "text/plain"))) r->mime = item;
}

static const struct ext_data_control_offer_v1_listener types = { .offer = mime };
static void advertised(void *data, Device *device, Offer *offer) {
    (void)device;
    Reader *r = data;
    if (r->pending) ext_data_control_offer_v1_destroy(r->pending);
    free(r->formats);
    r->formats = calloc(1, 16384);
    r->pending = offer;
    r->size = 0;
    r->mime = NULL;
    ext_data_control_offer_v1_add_listener(offer, &types, r);
}

static void selection_for(Reader *r, Offer *offer, int primary) {
    if (primary == r->primary) reset(r);
    if (!offer) return;
    if (offer != r->pending) { ext_data_control_offer_v1_destroy(offer); return; }
    r->pending = NULL;
    if (r->armed && primary == r->primary && r->mime && r->formats) {
        // Preserve this offer's complete MIME list until Blood decides.
        r->current = offer;
        r->offer_formats = r->formats;
        r->offer_mime = r->mime;
        r->formats = NULL;
        r->mime = NULL;
    } else ext_data_control_offer_v1_destroy(offer);
}

static void regular(void *data, Device *d, Offer *offer) { (void)d; selection_for(data, offer, 0); }
static void primary(void *data, Device *d, Offer *offer) { (void)d; selection_for(data, offer, 1); }
static void finished(void *data, Device *d) { (void)d; ((Reader *)data)->failed = 1; }
static const struct ext_data_control_device_v1_listener events = {
    .data_offer = advertised, .selection = regular, .finished = finished, .primary_selection = primary
};

static void global(void *data, struct wl_registry *reg, uint32_t name, const char *iface, uint32_t ver) {
    Reader *r = data;
    (void)ver;
    if (!r->seat && !strcmp(iface, "wl_seat"))
        r->seat = wl_registry_bind(reg, name, &wl_seat_interface, 1);
    if (!r->manager && !strcmp(iface, "ext_data_control_manager_v1"))
        r->manager = wl_registry_bind(reg, name, &ext_data_control_manager_v1_interface, 1);
}
static void removed(void *data, struct wl_registry *reg, uint32_t name) {
    (void)data; (void)reg; (void)name;
}
static const struct wl_registry_listener registry = { global, removed };

void xcast_wayland_stop(Reader *r) {
    if (!r) return;
    reset(r);
    if (r->pending) ext_data_control_offer_v1_destroy(r->pending);
    if (r->device) ext_data_control_device_v1_destroy(r->device);
    if (r->manager) ext_data_control_manager_v1_destroy(r->manager);
    if (r->seat) wl_seat_destroy(r->seat);
    if (r->registry) wl_registry_destroy(r->registry);
    if (r->display) wl_display_disconnect(r->display);
    free(r->formats);
    free(r->buffer);
    free(r);
}

Reader *xcast_wayland_watch(int primary_clip, uint64_t limit) {
    if (!limit || limit > 1048576) return NULL;
    Reader *r = calloc(1, sizeof *r);
    if (!r) return NULL;
    r->primary = primary_clip;
    r->fd = -1;
    r->limit = limit;
    r->buffer = malloc(limit + 1);
    r->display = wl_display_connect(NULL);
    if (!r->display || !r->buffer) goto fail;
    r->registry = wl_display_get_registry(r->display);
    if (!r->registry || wl_registry_add_listener(r->registry, &registry, r) < 0 ||
        wl_display_roundtrip(r->display) < 0 || !r->manager || !r->seat) goto fail;
    r->device = ext_data_control_manager_v1_get_data_device(r->manager, r->seat);
    if (!r->device || ext_data_control_device_v1_add_listener(r->device, &events, r) < 0 ||
        wl_display_roundtrip(r->display) < 0 || r->failed) goto fail;
    // Ignore the initial selection, especially when leaving privacy mode.
    r->armed = 1;
    return r;
fail:
    xcast_wayland_stop(r);
    return NULL;
}

const char *xcast_wayland_offer(Reader *r) {
    if (!r || r->failed) return "";
    struct pollfd fd = { wl_display_get_fd(r->display), POLLIN, 0 };
    wl_display_flush(r->display);
    if (poll(&fd, 1, 0) > 0 && wl_display_dispatch(r->display) < 0) r->failed = 1;
    if (r->failed) reset(r);
    return r->current ? r->offer_formats : "";
}

void xcast_wayland_receive(Reader *r, int allowed) {
    if (!r->current) return;
    int fds[2];
    if (allowed && pipe2(fds, O_CLOEXEC) == 0) {
        if (fcntl(fds[0], F_SETFL, O_NONBLOCK) == 0) {
            r->fd = fds[0];
            *strchr(r->offer_mime, '\n') = 0;
            ext_data_control_offer_v1_receive(r->current, r->offer_mime, fds[1]);
            wl_display_flush(r->display);
        } else close(fds[0]);
        close(fds[1]);
    }
    ext_data_control_offer_v1_destroy(r->current);
    r->current = NULL;
}

const char *xcast_wayland_text(Reader *r) {
    if (!r || r->fd < 0) return "";
    ssize_t n = read(r->fd, r->buffer + r->used, r->limit + 1 - r->used);
    if (n < 0) return "";
    if (n > 0) {
        if (memchr(r->buffer + r->used, 0, n) || (r->used += n) > r->limit) reset(r);
        return "";
    }
    r->buffer[r->used] = 0;
    reset(r);
    return r->buffer;
}
#else
void *xcast_wayland_watch(int primary, uint64_t limit) { (void)primary; (void)limit; return NULL; }
void xcast_wayland_stop(void *r) { (void)r; }
const char *xcast_wayland_offer(void *r) { (void)r; return ""; }
void xcast_wayland_receive(void *r, int allowed) { (void)r; (void)allowed; }
const char *xcast_wayland_text(void *r) { (void)r; return ""; }
#endif

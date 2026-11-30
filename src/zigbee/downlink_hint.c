#include "downlink_hint.h"
#include "hal/tasks.h"
#include <string.h>

#define SLOT_USED       0x01
#define SLOT_SEND       0x02   /* a hint waits for the task */
#define SLOT_WAITING    0x04   /* << i: try i of the child went up, nothing came down since */
#define SLOT_LAST       0x10   /* try 1 is the newer one */

/* The gap after the level-th hint in a row: 60 s doubled per level up to the cap (level 7). */
#define LEVEL_MAX       7

/* The child's last two APS-ACK-requested frames to 0x0000 (two sent back to back, a report and
 * a check-in at a wake, are retried in turn). */
#define TRIES           2

typedef struct {
    uint32_t t_try[TRIES];    /* that frame came (its last copy) */
    uint32_t t_seen;          /* the child's last signal or frame of interest (slot reuse) */
    uint32_t t_signal;        /* its last signal, a hint sent or not, or the last hint */
    uint32_t t_hint;          /* the last hint (with level > 0) */
    uint16_t child;
    uint8_t  flags;
    uint8_t  level;           /* hints in a row (0: none) */
    uint8_t  aps_ctr[TRIES];  /* that frame's APS counter */
    uint8_t  nwk_seq[TRIES];  /* and NWK sequence number */
} dh_slot_t;

/* Zeroed at start-up: every slot free, the whole budget there. */
static struct {
    dh_slot_t  slot[DOWNLINK_HINT_SLOTS];
    hal_task_t task;
    uint32_t   t_refill;  /* the next budget hint comes back DOWNLINK_HINT_REFILL_S from here */
    uint8_t    spent;     /* of DOWNLINK_HINT_BUDGET */
    uint8_t    tries;     /* sends tried without a buffer */
} dh;

static uint32_t dh_gap(uint8_t level) {
    return level >= LEVEL_MAX ? DOWNLINK_HINT_GAP_MAX_S :
           (uint32_t)DOWNLINK_HINT_GAP_S << (level - 1);
}

/* The child's own gap is over (or it had no hint in a row). */
static uint8_t dh_gap_over(const dh_slot_t *s, uint32_t now) {
    return !s->level || now - s->t_hint >= dh_gap(s->level);
}

/* Is there router-wide budget left? Gives back what has come back since. */
static uint8_t dh_budget(uint32_t now) {
    while (dh.spent && now - dh.t_refill >= DOWNLINK_HINT_REFILL_S) {
        dh.spent--;
        dh.t_refill += DOWNLINK_HINT_REFILL_S;
    }
    return dh.spent < DOWNLINK_HINT_BUDGET;
}

static dh_slot_t *dh_find(uint16_t addr) {
    for (uint8_t i = 0; i < DOWNLINK_HINT_SLOTS; i++) {
        if ((dh.slot[i].flags & SLOT_USED) && dh.slot[i].child == addr) {
            return &dh.slot[i];
        }
    }
    return NULL;
}

/* A slot for a child: its own, a free one, or the one heard from longest ago. */
static dh_slot_t *dh_take(uint16_t child, uint32_t now) {
    dh_slot_t *s = dh_find(child);

    if (s) {
        return s;
    }
    s = &dh.slot[0];
    for (uint8_t i = 0; i < DOWNLINK_HINT_SLOTS; i++) {
        if (!(dh.slot[i].flags & SLOT_USED)) {
            s = &dh.slot[i];
            break;
        }
        if (now - dh.slot[i].t_seen > now - s->t_seen) {
            s = &dh.slot[i];
        }
    }
    memset(s, 0, sizeof(*s));
    s->child = child;
    s->flags = SLOT_USED;
    return s;
}

/* The sends, from the task queue: not from inside the stack's frame handling. Each one checked
 * again (another hint may have gone since, the child may have left); one without a buffer stays
 * for a few more tries and spends nothing, the next signal tries again after that. */
static void dh_task(void *arg) {
    uint32_t now   = downlink_hint_now_s();
    uint8_t  again = 0;

    (void)arg;
    for (uint8_t i = 0; i < DOWNLINK_HINT_SLOTS; i++) {
        dh_slot_t *s = &dh.slot[i];

        if (!(s->flags & SLOT_SEND)) {
            continue;
        }
        if (!dh_gap_over(s, now) || !dh_budget(now)) {
            s->flags &= (uint8_t) ~SLOT_SEND;
        } else if (!downlink_hint_is_child(s->child)) {
            memset(s, 0, sizeof(*s));           /* gone: forget it */
        } else if (!downlink_hint_send(s->child)) {
            if (dh.tries + 1u < DOWNLINK_HINT_SEND_TRIES) {
                again = 1;
            } else {
                s->flags &= (uint8_t) ~SLOT_SEND;
            }
        } else {
            s->flags   &= (uint8_t) ~SLOT_SEND;
            s->t_hint   = now;
            s->t_signal = now;
            if (s->level < LEVEL_MAX) {
                s->level++;
            }
            if (!dh.spent) {
                dh.t_refill = now;
            }
            dh.spent++;
        }
    }
    if (again) {
        dh.tries++;
        hal_tasks_schedule(&dh.task, DOWNLINK_HINT_SEND_RETRY_MS);
    }
}

/* A signal of the child: each whole hour since its last signal (or the last hint) takes one
 * doubling back, then a hint if its gap is over and the budget allows. */
static void dh_want(dh_slot_t *s, uint32_t now) {
    for (uint32_t q = now - s->t_signal; s->level && q >= DOWNLINK_HINT_GAP_MAX_S;
         q -= DOWNLINK_HINT_GAP_MAX_S) {
        s->level--;
    }
    s->t_signal = now;
    if (!dh_gap_over(s, now) || !dh_budget(now)) {
        return;
    }
    s->flags       |= SLOT_SEND;
    dh.tries        = 0;
    dh.task.handler = dh_task;
    hal_tasks_schedule(&dh.task, 0);
}

/* An APS data frame (no extended header): to 0x0000 with an APS ACK requested, unicast (APS
 * security allowed: the header stays plaintext). */
static uint8_t dh_is_try(const downlink_hint_frame_t *f) {
    return f->nwk_dst == 0x0000 && f->aps_len >= 8 && (f->aps[0] & 0xCF) == 0x40;
}

/* A ZDO NWK_addr_req (profile 0, cluster 0, endpoints 0; unicast or broadcast, no APS security)
 * for the trust centre's IEEE address: TSN, IEEE address, request type. */
static uint8_t dh_is_addr_req(const downlink_hint_frame_t *f) {
    const uint8_t *a = f->aps;

    return f->aps_len >= 8 + 10 && (a[0] & (uint8_t) ~0x48) == 0 &&
           !(a[1] | a[2] | a[3] | a[4] | a[5] | a[6]) && downlink_hint_is_tc(a + 9);
}

void downlink_hint_nwk_frame(const downlink_hint_frame_t *f) {
    dh_slot_t *s = dh_find(f->nwk_dst);
    uint32_t   now;
    uint8_t    addr_req;
    uint8_t    ctr;
    uint8_t    i;

    if (s) {
        /* a frame for a child came down: the wait for a retry ends (both tries); its gaps stay,
         * only time without a signal takes them back */
        s->flags &= (uint8_t) ~(SLOT_WAITING | SLOT_WAITING << 1);
        return;
    }
    /* the rest only from the child itself, as data */
    if (!f->data || f->mac_src != f->nwk_src) {
        return;
    }
    addr_req = dh_is_addr_req(f);
    if (!addr_req && !dh_is_try(f)) {
        return;
    }
    if (!downlink_hint_is_child(f->nwk_src)) {
        s = dh_find(f->nwk_src);
        if (s) {
            memset(s, 0, sizeof(*s));           /* a router now, or no longer ours */
        }
        return;
    }
    now       = downlink_hint_now_s();
    s         = dh_take(f->nwk_src, now);
    s->t_seen = now;
    if (addr_req) {
        dh_want(s, now);
        return;
    }
    /* the try with this APS counter, else the older one makes room */
    ctr = f->aps[7];
    i   = s->aps_ctr[0] == ctr ? 0 : s->aps_ctr[1] == ctr ? 1 : !(s->flags & SLOT_LAST);
    if ((s->flags & (SLOT_WAITING << i)) && s->aps_ctr[i] == ctr && f->nwk_seq != s->nwk_seq[i] &&
        now - s->t_try[i] <= DOWNLINK_HINT_RETRY_S) {
        dh_want(s, now);
    }
    s->flags      = (uint8_t)((s->flags & ~SLOT_LAST) | (SLOT_WAITING << i) | (i ? SLOT_LAST : 0));
    s->aps_ctr[i] = ctr;
    s->nwk_seq[i] = f->nwk_seq;
    s->t_try[i]   = now;
}

#ifdef MCU_FLASHER_DUMP

uint32_t g_downlink_hint_bench;

static struct {
    uint32_t until;    /* the drop ends (s) */
    uint16_t target;   /* the send-now hint */
} bench;

static void bench_send(void *arg) {
    (void)arg;
    downlink_hint_send(bench.target);
}

static hal_task_t bench_task = { .handler = bench_send };

void downlink_hint_bench_on_write(void) {
    uint32_t v = g_downlink_hint_bench;

    if (v & DOWNLINK_HINT_BENCH_SEND_NOW) {
        g_downlink_hint_bench = 0;
        bench.target          = (uint16_t)v;
        hal_tasks_schedule(&bench_task, 0);
        return;
    }
    if (!((v >> 16) & 0xFFu) || !((v >> 24) & 0x3Fu)) {
        g_downlink_hint_bench = 0;
        return;
    }
    bench.until = downlink_hint_now_s() + ((v >> 24) & 0x3Fu) * 60u;
}

uint8_t downlink_hint_bench_drop(const downlink_hint_frame_t *f) {
    uint32_t v = g_downlink_hint_bench;
    uint8_t  n = (uint8_t)(v >> 16);

    if (!v) {
        return 0;
    }
    if ((int32_t)(bench.until - downlink_hint_now_s()) <= 0) {
        g_downlink_hint_bench = 0;              /* the time is up (read as 0 from the next frame) */
        return 0;
    }
    if (f->nwk_dst != (uint16_t)v) {
        return 0;
    }
    if ((v & DOWNLINK_HINT_BENCH_ACK_ONLY) &&
        !(f->data && f->aps_len >= 1 && (f->aps[0] & 0x03) == 0x02)) {
        return 0;
    }
    if (n != DOWNLINK_HINT_BENCH_FRAMES_ANY) {
        n--;
        g_downlink_hint_bench = n ? (v & ~(0xFFul << 16)) | ((uint32_t)n << 16) : 0;
    }
    return 1;
}

#endif

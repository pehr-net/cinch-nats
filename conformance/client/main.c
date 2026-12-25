/* Answers a server's questions of conformance/questions.py with nats.c's parser, and those that are a header
 * block with its reader of headers: main FILE.
 *
 * nats.c's parser.c, msg.c, hash.c, buf.c and util.c are built as they are. This file stands in for the connection: the
 * functions the parser calls with a message print it. Each question goes to a new parser whole. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "natsp.h"
#include "conn.h"

static void put(const char *b, int n)
{
    putchar('x');
    for (int i = 0; i < n; i++)
        printf("%02x", (unsigned char) b[i]);
}

static void text(const char *name, const char *b, int n)
{
    printf("%s ", name);
    put(b, n);
    printf("; ");
}

/* The names of a header block, each with its values, in the table's own order. A status and its
 * description are under the names nats.c gives them, Status and Description. */
static void block(const char *data, int size)
{
    natsMsg *m = NULL;
    const char **keys = NULL;
    int n = 0;
    natsStatus s = natsMsg_create(&m, "s", 1, NULL, 0, data, size, size);

    if (s == NATS_OK) s = natsMsgHeader_Keys(m, &keys, &n);
    for (int i = 0; s == NATS_OK && i < n; i++)
    {
        const char **values = NULL;
        int count = 0;

        s = natsMsgHeader_Values(m, keys[i], &values, &count);
        put(keys[i], (int) strlen(keys[i]));
        for (int k = 0; s == NATS_OK && k < count; k++)
        {
            printf(" ");
            put(values[k], (int) strlen(values[k]));
        }
        printf("; ");
        free(values);
    }
    printf("%s", s == NATS_OK || s == NATS_NOT_FOUND ? "end" : "no");
    free(keys);
    natsMsg_free(m);
}

natsStatus natsConn_processMsg(natsConnection *nc, char *buf, int len)
{
    natsMsgArg *m = &nc->ps->ma;
    int h = m->hdr;

    printf("msg ");
    put(natsBuf_Data(m->subject), natsBuf_Len(m->subject));
    printf(" %lld ", (long long) m->sid);
    if (m->reply == NULL) printf("-");
    else put(natsBuf_Data(m->reply), natsBuf_Len(m->reply));
    printf(" ");
    if (h < 0) printf("-");
    else put(buf, h);
    printf(" ");
    put(buf + (h < 0 ? 0 : h), len - (h < 0 ? 0 : h));
    printf("; ");
    return NATS_OK;
}

void natsConn_processOK(natsConnection *nc) { (void) nc; printf("ok; "); }
void natsConn_processPing(natsConnection *nc) { (void) nc; printf("ping; "); }
void natsConn_processPong(natsConnection *nc) { (void) nc; printf("pong; "); }
void natsConn_processErr(natsConnection *nc, char *b, int n) { (void) nc; text("err", b, n); }
void natsConn_processAsyncINFO(natsConnection *nc, char *b, int n) { (void) nc; text("info", b, n); }

void natsMutex_Lock(natsMutex *m) { (void) m; }
void natsMutex_Unlock(natsMutex *m) { (void) m; }

natsStatus nats_setErrorReal(const char *file, const char *func, int line, natsStatus s, const char *fmt, ...)
{
    (void) file; (void) func; (void) line; (void) fmt;
    return s;
}

natsStatus nats_updateErrStack(natsStatus s, const char *func) { (void) func; return s; }
const char *natsStatus_GetText(natsStatus s) { (void) s; return ""; }

int main(int argc, char **argv)
{
    FILE *in = argc == 2 ? fopen(argv[1], "rb") : NULL;
    char side;
    int size;

    if (in == NULL) return 2;
    while (fscanf(in, "%c %d", &side, &size) == 2 && fgetc(in) == '\n')
    {
        char *data = malloc((size_t) size + 1);
        if (data == NULL || fread(data, 1, (size_t) size, in) != (size_t) size) return 2;
        if (side == 's')
        {
            natsConnection *nc = calloc(1, sizeof(*nc));
            if (nc == NULL || natsParser_Create(&nc->ps) != NATS_OK) return 2;
            natsStatus s = natsParser_Parse(nc, data, size);
            printf("%s", s != NATS_OK ? "no" : nc->ps->state == OP_START ? "end" : "more");
            free(nc->ps);
            free(nc);
        }
        if (side == 'h') block(data, size);
        printf("\n");
        free(data);
    }
    return 0;
}

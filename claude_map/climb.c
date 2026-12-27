/* Where can a player get to by jumping, and with one teammate to stand on? See tools/climbs.py.
 * Every column of an 8-unit grid holds the heights at which a crouched player's box is free, from the brushes grown by
 * that box as the engine grows them. Then a flood from the starts: walk, step, jump, and a jump off a teammate's head. */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#define CELL 8
#define HALF 18.0
#define DUCK 48.0
#define MAXI 24
typedef struct { float lo, hi; float nz; int brush; } Gap;       /* free origin heights lo..hi, what the floor is */
typedef struct { int n; Gap g[MAXI]; } Col;
static int W, H; static double X0, Y0; static Col *cols;

static int cmp(const void *a, const void *b) { double d = ((double *)a)[0]-((double *)b)[0]; return d < 0 ? -1 : d > 0; }

int build(int w, int h, double x0, double y0, int nb, const int *first, const int *count, const double *planes, const double *bounds)
{
    W = w; H = h; X0 = x0; Y0 = y0; free(cols); cols = calloc((size_t)W*H, sizeof(Col));
    int *start = calloc((size_t)W*H+1, sizeof(int));
#define EACH(body) for (int b = 0; b < nb; b++) { const double *q = bounds+6*b; \
        int i0 = ceil((q[0]-HALF-X0)/CELL), i1 = floor((q[3]+HALF-X0)/CELL), j0 = ceil((q[1]-HALF-Y0)/CELL), j1 = floor((q[4]+HALF-Y0)/CELL); \
        if (i0 < 0) i0 = 0; if (j0 < 0) j0 = 0; if (i1 >= W) i1 = W-1; if (j1 >= H) j1 = H-1; \
        for (int j = j0; j <= j1; j++) for (int i = i0; i <= i1; i++) { body } }
    EACH(start[j*W+i+1]++;)
    for (int c = 0; c < W*H; c++) start[c+1] += start[c];
    int *list = malloc(sizeof(int)*(size_t)start[W*H]+4), *at = malloc(sizeof(int)*(size_t)W*H); memcpy(at, start, sizeof(int)*(size_t)W*H);
    EACH(list[at[j*W+i]++] = b;)
#pragma omp parallel for schedule(dynamic, 2048)
    for (int c = 0; c < W*H; c++) {
        double x = X0+(c%W)*CELL, y = Y0+(c/W)*CELL, iv[1024][4]; int n = 0;
        for (int k = start[c]; k < start[c+1] && n < 1024; k++) {
            int b = list[k]; double lo = -1e9, hi = 1e9, nz = 0; int out = 0;
            for (int p = 0; p < count[b] && !out; p++) {
                const double *q = planes+4*(first[b]+p);
                /* the plane moved out by the box: feet 24 below the origin, a crouched head 24 above it */
                double d = q[3]+HALF*(fabs(q[0])+fabs(q[1]))+(q[2] > 0 ? 24 : DUCK-24)*fabs(q[2])-q[0]*x-q[1]*y;
                if (fabs(q[2]) < 1e-6) { if (d <= .03) out = 1; }
                else if (q[2] > 0) { if (d/q[2] < hi) { hi = d/q[2]; nz = q[2]; } }
                else if (d/q[2] > lo) lo = d/q[2];
            }
            if (!out && lo < hi-.03) { iv[n][0] = lo; iv[n][1] = hi; iv[n][2] = nz; iv[n][3] = b; n++; }
        }
        qsort(iv, n, sizeof iv[0], cmp);
        Col *C = cols+c; double top = -1e9, nz = 0; int br = -1;
        for (int k = 0; k <= n; k++) {
            double lo = k < n ? iv[k][0] : 1e9;
            if (lo > top+.1 && br >= 0 && C->n < MAXI) C->g[C->n++] = (Gap){ top, lo > 4096 ? 4096 : lo, nz, br };
            if (k < n && iv[k][1] > top) { top = iv[k][1]; nz = iv[k][2]; br = iv[k][3]; }
        }
    }
    free(start); free(list); free(at);
    return 0;
}

static double rise(double d, double speed) { double t = d/speed, a = 270./800; return t <= a ? 270*270/1600. : 270*t-400*t*t; }

typedef struct { int c, k; float d; } Q;
/* From node (c,k) with `more` under the feet: every floor the jump lands on. mark = how reached. from = where from. */
static int jump(int c, int k, double more, double speed, double reach, unsigned char *mark, int *from, unsigned char how, Q *q, int *seen, int stamp, int *fresh)
{
    int n = 0, m = 0, nf = 0; double z0 = cols[c].g[k].lo+more;
    if (more > 9 && cols[c].g[k].hi < z0) return 0;              /* no room on the teammate's head */
    q[n++] = (Q){ c, k, 0 }; seen[c*MAXI+k] = stamp;
    while (m < n) {
        Q u = q[m++]; double hu = fmin(z0+rise(u.d, speed)+18, cols[u.c].g[u.k].hi);
        if (hu < cols[u.c].g[u.k].lo) continue;
        for (int dj = -1; dj <= 1; dj++) for (int di = -1; di <= 1; di++) {
            if (!di && !dj) continue;
            int i = u.c%W+di, j = u.c/W+dj; if (i < 0 || j < 0 || i >= W || j >= H) continue;
            int v = j*W+i; double d = hypot(i-c%W, j-c/W)*CELL; if (d > reach) continue;
            double h = z0+rise(d, speed);                        /* the feet's origin at best, 18 more to step on landing */
            for (int g = 0; g < cols[v].n; g++) {
                Gap *a = &cols[v].g[g], *b = &cols[u.c].g[u.k];
                if (seen[v*MAXI+g] == stamp || a->lo > h+18) continue;
                if (fmin(fmin(a->hi, b->hi), h+18) < fmax(a->lo, b->lo)) continue;
                if (a->lo > h && a->nz < .7) continue;
                seen[v*MAXI+g] = stamp; q[n++] = (Q){ v, g, d };
                if (a->nz >= .7 && !mark[v*MAXI+g] && a->lo > z0-more-400) {
#pragma omp critical
                    if (!mark[v*MAXI+g]) { mark[v*MAXI+g] = how; from[v*MAXI+g] = c*MAXI+k; fresh[nf++] = v*MAXI+g; }
                }
            }
        }
    }
    return nf;
}

/* The floors a step away. 1 if one of the eight sides has none: only from there can a jump lead anywhere new, since a jump
 * from further in passes over such a place no higher than a jump from it. */
static int walk(int c, int k, unsigned char *mark, int *from, unsigned char how, int *fresh, int *nf)
{
    int edge = 0; Gap *a = &cols[c].g[k];
    for (int dj = -1; dj <= 1; dj++) for (int di = -1; di <= 1; di++) {
        if (!di && !dj) continue;
        int i = c%W+di, j = c/W+dj, ok = 0; if (i < 0 || j < 0 || i >= W || j >= H) continue;
        for (int g = 0; g < cols[j*W+i].n; g++) { Gap *b = &cols[j*W+i].g[g]; int v = (j*W+i)*MAXI+g;
            if (b->nz < .7 || fabs(b->lo-a->lo) > 18 || fmin(a->hi, b->hi) < fmax(a->lo, b->lo)) continue;
            ok = 1;
            if (!mark[v]) {
#pragma omp critical
                if (!mark[v]) { mark[v] = how; from[v] = c*MAXI+k; fresh[(*nf)++] = v; }
            }
        }
        if (!ok) edge = 1;
    }
    return edge;
}

/* mark: 1 walked (given and stepped), 2 jumped alone, 3 with a boost somewhere on the way */
/* 3 and 4 units more than a jump and a teammate give: what only just fails counts as reached.
 * One boost on the way, no more: whoever was boosted up stands there alone. `stop`: places reached and not left again, or NULL. */
int flood(int ns, const double *src, unsigned char *mark, int *from, int boosts, const unsigned char *stop)
{
    size_t N = (size_t)W*H*MAXI; int *todo = malloc(sizeof(int)*N/4), *next = malloc(sizeof(int)*N/4); int n = 0, total = 0;
    for (int s = 0; s < ns; s++) {
        int i = lrint((src[3*s]-X0)/CELL), j = lrint((src[3*s+1]-Y0)/CELL); if (i < 0 || j < 0 || i >= W || j >= H) continue;
        for (int g = 0; g < cols[j*W+i].n; g++) { Gap *a = &cols[j*W+i].g[g];
            if (a->nz >= .7 && fabs(a->lo-src[3*s+2]) < 28 && !mark[(j*W+i)*MAXI+g]) { mark[(j*W+i)*MAXI+g] = 1; from[(j*W+i)*MAXI+g] = -1; todo[n++] = (j*W+i)*MAXI+g; } }
    }
    int *all = malloc(sizeof(int)*N/4); int na = 0;
    for (int stage = 2; stage <= (boosts ? 3 : 2); stage++) {
        if (stage == 3) { n = na; memcpy(todo, all, sizeof(int)*na); na = 0; }
        while (n) {
            int nn = 0;
            for (int k = 0; k < n; k++) all[na++] = todo[k];
#pragma omp parallel
            {
                Q *q = malloc(sizeof(Q)*400000); int *seen = calloc(N, sizeof(int)), *fresh = malloc(sizeof(int)*400000), stamp = 0;
#pragma omp for schedule(dynamic, 256)
                for (int k = 0; k < n; k++) {
                    if (stop && stop[todo[k]]) continue;
                    int c = todo[k]/MAXI, g = todo[k]%MAXI, m = 0, edge = walk(c, g, mark, from, stage, fresh, &m);
                    if (m) {
#pragma omp critical(nx)
                        { memcpy(next+nn, fresh, sizeof(int)*m); nn += m; }
                    }
                    if (!edge) continue;
                    m = jump(c, g, 3, 420, 330, mark, from, stage, q, seen, ++stamp, fresh);
                    if (m) {
#pragma omp critical(nx)
                        { memcpy(next+nn, fresh, sizeof(int)*m); nn += m; }
                    }
                    if (stage == 3 && mark[todo[k]] < 3) { m = jump(c, g, 76, 352, 250, mark, from, stage, q, seen, ++stamp, fresh);
                        if (m) {
#pragma omp critical(nx)
                            { memcpy(next+nn, fresh, sizeof(int)*m); nn += m; } } }
                }
                free(q); free(seen); free(fresh);
            }
            int *t = todo; todo = next; next = t; n = nn; total += nn;
        }
    }
    free(todo); free(next); free(all);
    return total;
}

int count(void) { int n = 0; for (int c = 0; c < W*H; c++) n += cols[c].n; return n; }

int nodes(unsigned char *mark, int *from, double *out, int most)
{
    int n = 0;
    for (int c = 0; c < W*H; c++) for (int g = 0; g < cols[c].n; g++) { size_t i = (size_t)c*MAXI+g;
        if (mark[i] && n < most) { double *o = out+7*n++; o[0] = X0+(c%W)*CELL; o[1] = Y0+(c/W)*CELL; o[2] = cols[c].g[g].lo-24;
            o[3] = mark[i]; o[4] = from[i]; o[5] = i; o[6] = cols[c].g[g].brush; } }
    return n;
}

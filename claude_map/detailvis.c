/* Which groups of surfaces can be seen from given points: six square views a point,
   rasterised in software. See detailvis.py. */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <omp.h>
enum { OCCLUDES = 1, TWO_SIDED = 2 };

/* Draw one triangle (view space: right, up, ahead). mode 1 writes depth and owner,
   mode 0 only marks the pixels where it is in front. */
static void draw(const float v[3][3], int n, int own, int mode, float *z, int *who)
{
    float p[4][3]; int k = 0;
    for (int i = 0; i < 3; i++) {            /* cut at the near plane */
        const float *a = v[i], *b = v[(i+1)%3];
        if (a[2] > 1.f) { memcpy(p[k++], a, 12); }
        if ((a[2] > 1.f) != (b[2] > 1.f)) {
            float t = (1.f-a[2])/(b[2]-a[2]);
            for (int j = 0; j < 3; j++) p[k][j] = a[j]+t*(b[j]-a[j]);
            k++;
        }
    }
    if (k < 3) return;
    float s[4][3];
    for (int i = 0; i < k; i++) {
        float w = 1.f/p[i][2];
        s[i][0] = (p[i][0]*w+1)*.5f*n; s[i][1] = (p[i][1]*w+1)*.5f*n; s[i][2] = w;
    }
    for (int f = 1; f+1 < k; f++) {
        const float *a = s[0], *b = s[f], *c = s[f+1];
        float area = (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
        if (fabsf(area) < 1e-9f) continue;
        float lx = fminf(a[0], fminf(b[0], c[0])), hx = fmaxf(a[0], fmaxf(b[0], c[0]));
        float ly = fminf(a[1], fminf(b[1], c[1])), hy = fmaxf(a[1], fmaxf(b[1], c[1]));
        if (hx < 0 || hy < 0 || lx > n || ly > n) continue;
        int x0 = lx < 0 ? 0 : (int)lx, x1 = hx >= n ? n-1 : (int)hx, y0 = ly < 0 ? 0 : (int)ly, y1 = hy >= n ? n-1 : (int)hy;
        float inv = 1.f/area;
        for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++) {
            float px = x+.5f, py = y+.5f;
            float u = ((px-a[0])*(c[1]-a[1])-(py-a[1])*(c[0]-a[0]))*inv;
            float w = ((b[0]-a[0])*(py-a[1])-(b[1]-a[1])*(px-a[0]))*inv;
            if (u < 0 || w < 0 || u+w > 1) continue;
            float d = a[2]+u*(b[2]-a[2])+w*(c[2]-a[2]); int q = y*n+x;
            if (mode) { if (d > z[q]) { z[q] = d; who[q] = own; } }
            else if (d > z[q]*.9999f) who[q] = own;
        }
    }
}

/* tri: ntri*9 floats, plane: ntri*4 (front where n.e > d). list: the
   triangles to draw, in blocks list[block[b]] .. list[block[b+1]] with a box each (middle, half size). seen: a byte per cell
   and group, set where a group shows. With check set nothing is written to seen: missed[p]
   counts the pixels of groups that seen does not hold, and wrong gets those groups. */
void look(const float *tri, const float *plane, const int *group, const unsigned char *kind,
          const float *pts, const int *cell, int npts, const int *list, const float *box, const long *block, long nblocks,
          int ngroups, int n, int check, unsigned char *seen, unsigned char *wrong, int *missed)
{
    #pragma omp parallel
    {
        float *z = malloc(sizeof(float)*n*n); int *who = malloc(sizeof(int)*n*n), *thin = malloc(sizeof(int)*n*n);
        #pragma omp for schedule(dynamic, 4)
        for (int p = 0; p < npts; p++) {
            const float *e = pts+3*p; int c = cell[p]; 
            unsigned char *row = seen+(long)c*ngroups;
            for (int face = 0; face < 6; face++) {
                int ax = face/2; float sg = face & 1 ? -1.f : 1.f;
                for (int i = 0; i < n*n; i++) { z[i] = 0; who[i] = thin[i] = -1; }
                for (int pass = 0; pass < 2; pass++) for (long b = 0; b < nblocks; b++) {
                  const float *x = box+6*b; float h = (x[ax]-e[ax])*sg+x[3+ax];
                  int s = (ax+1)%3, y = (ax+2)%3; float r0 = x[s]-e[s], u0 = x[y]-e[y];
                  if (h <= 1 || r0-x[3+s] > h || -r0-x[3+s] > h || u0-x[3+y] > h || -u0-x[3+y] > h) continue;
                  for (long i = block[b]; i < block[b+1]; i++) {
                    int t = list[i], occ = kind[t] & OCCLUDES;
                    if (pass ? occ || group[t] < 0 : !occ) continue;
                    const float *q = plane+4*t;
                    if (!(kind[t] & TWO_SIDED) && q[0]*e[0]+q[1]*e[1]+q[2]*e[2] <= q[3]) continue;
                    float v[3][3]; int out[5] = {0};
                    for (int j = 0; j < 3; j++) {
                        const float *w = tri+9*t+3*j;
                        float r = w[(ax+1)%3]-e[(ax+1)%3], u = w[(ax+2)%3]-e[(ax+2)%3], h = (w[ax]-e[ax])*sg;
                        v[j][0] = r; v[j][1] = u; v[j][2] = h;
                        out[0] += h <= 1; out[1] += r > h; out[2] += -r > h; out[3] += u > h; out[4] += -u > h;
                    }
                    if (out[0] == 3 || out[1] == 3 || out[2] == 3 || out[3] == 3 || out[4] == 3) continue;
                    draw(v, n, group[t], !pass, z, pass ? thin : who);
                  }
                }
                for (int i = 0; i < n*n; i++) for (int k = 0; k < 2; k++) {
                    int g = k ? thin[i] : who[i];
                    if (g < 0) continue;
                    if (check) { if (!row[g]) { missed[p]++; wrong[(long)c*ngroups+g] = 1; } }
                    else row[g] = 1;
                }
            }
        }
        free(z); free(who); free(thin);
    }
}

/* Paints triangles in drawing order as the graphics card does: see hidden.py. */
#include <math.h>
#define LEAST(a, b) ((a) < (b) ? (a) : (b))
#define MOST(a, b) ((a) > (b) ? (a) : (b))

/* p: right, up, ahead of each corner; id: the surface of each triangle. near holds 1/ahead
   of the nearest so far, owner its surface, layers how often each pixel was painted, and
   painted how many pixels each surface painted. */
void paint(const double *p, const int *id, long n, int W, int H, double focal,
           float *near, int *owner, unsigned short *layers, double *painted)
{
    for (long t = 0; t < n; t++) {
        double x[3], y[3], w[3];
        for (int k = 0; k < 3; k++) {
            const double *q = p + t*9 + k*3;
            w[k] = 1/q[2];
            x[k] = W*.5 + q[0]*w[k]*focal*W*.5;
            y[k] = H*.5 - q[1]*w[k]*focal*W*.5;
        }
        double area = (x[1]-x[0])*(y[2]-y[0]) - (x[2]-x[0])*(y[1]-y[0]);
        if (fabs(area) < 1e-9) continue;
        int x0 = MOST(0, ceil(LEAST(x[0], LEAST(x[1], x[2])) - .5)), x1 = LEAST(W-1, floor(MOST(x[0], MOST(x[1], x[2])) - .5));
        int y0 = MOST(0, ceil(LEAST(y[0], LEAST(y[1], y[2])) - .5)), y1 = LEAST(H-1, floor(MOST(y[0], MOST(y[1], y[2])) - .5));
        for (int j = y0; j <= y1; j++)
            for (int i = x0; i <= x1; i++) {
                double X = i+.5, Y = j+.5;
                double a = ((x[1]-X)*(y[2]-Y) - (x[2]-X)*(y[1]-Y))/area, b = ((x[2]-X)*(y[0]-Y) - (x[0]-X)*(y[2]-Y))/area, c = 1-a-b;
                if (a < 0 || b < 0 || c < 0) continue;
                float d = a*w[0] + b*w[1] + c*w[2];
                int k = j*W+i;
                if (d < near[k]*(1-1e-5f)) continue;
                if (d > near[k]) near[k] = d;
                owner[k] = id[t];
                layers[k]++;
                painted[id[t]]++;
            }
    }
}

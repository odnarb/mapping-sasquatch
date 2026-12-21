// Fixed 40-frame windows and 8-frame warping radius from vocal_phrase.py.
// Group the same frame pair across comparisons for coalesced memory access.
extern "C" __global__ void local_cost(
    const double *q, const double *a, double *cost, int pairs, int na, int dim)
{
    const int pair = blockIdx.x * blockDim.x + threadIdx.x;
    if (pair >= pairs) return;
    const int ij = blockIdx.y;
    const int x = ((pair / na) * 40 + ij / 40) * dim;
    const int y = ((pair % na) * 40 + ij % 40) * dim;
    double value = 0.;
    for (int k = 0; k < dim; ++k) {
        const double diff = q[x+k] - a[y+k];
        value += diff * diff;
    }
    cost[ij * pairs + pair] = value;
}

// One thread per ordered window pair. Reuse all local costs across orders.
extern "C" __global__ void warp_cost(
    const double *cost, const int *orders, double *out, int pairs)
{
    const int pair = blockIdx.x * blockDim.x + threadIdx.x;
    if (pair >= pairs) return;
    const int p = blockIdx.y;
    const double inf = __longlong_as_double(0x7ff0000000000000LL);
    // Position s is j-i+8. The previous row's s, s+1 are diagonal and up.
    // Entry 17 is the right boundary. Seed (-1,-1) with zero.
    double band[18];
    #pragma unroll
    for (int s = 0; s < 18; ++s) band[s] = s == 8 ? 0. : inf;
    #pragma unroll 1
    for (int i = 0; i < 40; ++i) {
        const int row = orders[40*p+i] * 40;
        double left = inf;
        #pragma unroll
        for (int s = 0; s < 17; ++s) {
            const int j = i + s - 8;
            if (j >= 0 && j < 40) {
                const double c = cost[(row+j)*pairs+pair];
                left = c + fmin(band[s] + c, fmin(band[s+1], left));
            } else {
                left = inf;
            }
            band[s] = left;
        }
    }
    out[p*pairs+pair] = band[8]/80.;
}

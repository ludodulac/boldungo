"""One monotone coordinate warp for coplanar façade geometry and aperture frames."""
from bisect import bisect_right

def remap(coordinate, source, target):
    if (len(source) != len(target) or len(source)<2
            or any(b<=a for a,b in zip(source,source[1:]))
            or any(b<=a for a,b in zip(target,target[1:]))
            or source[0] != target[0] or source[-1] != target[-1]):
        raise ValueError('Require increasing knots and frozen façade ends')
    if not source[0]<coordinate<source[-1]:
        return coordinate
    i=bisect_right(source,coordinate)-1
    t=(coordinate-source[i])/(source[i+1]-source[i])
    return target[i] + t*(target[i+1]-target[i])

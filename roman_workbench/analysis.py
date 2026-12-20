"""Optional, explicitly approximate PSF homogenization and residual analysis.

Use measured PSFs or kernels from STPSF/photutils for final science. This Gaussian
approximation is a diagnostic only, not an emission-line measurement.
"""
import numpy as np
from scipy.ndimage import gaussian_filter

def match_gaussian(image, measured_fwhm_px, target_fwhm_px):
    if not np.isfinite([measured_fwhm_px,target_fwhm_px]).all() or not 0 < measured_fwhm_px <= target_fwhm_px:
        raise ValueError('Positive measured FWHM and target >= measured FWHM required')
    valid=np.isfinite(image)
    sig=np.sqrt(target_fwhm_px**2-measured_fwhm_px**2)/2.354820045
    if sig<1e-6:return image.astype('f4',copy=True)
    support=gaussian_filter(valid.astype('f4'),sig,mode='constant',cval=0)
    values=gaussian_filter(np.where(valid,image,0).astype('f4'),sig,mode='constant',cval=0)
    out=np.full_like(values,np.nan); good=support>.999;out[good]=values[good]/support[good];return out

def residual(a,b,alpha=1.,offset=0.,sigma_b=None,min_snr=5.):
    if a.shape!=b.shape:raise ValueError('Registered equal shapes required')
    if not np.isfinite([alpha,offset,min_snr]).all() or alpha<0 or min_snr<0:raise ValueError('Invalid residual parameters')
    good=np.isfinite(a)&np.isfinite(b); out=np.where(good,a-alpha*b-offset,np.nan).astype('f4')
    ratio=np.full(a.shape,np.nan,'f4'); ok=good&(a>0)&(b>0)
    if sigma_b is not None:ok &= np.isfinite(sigma_b)&(sigma_b>0)&(b>=min_snr*sigma_b)
    ratio[ok]=a[ok]/b[ok];return out,ratio

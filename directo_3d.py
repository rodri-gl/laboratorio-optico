import numpy as np
from pathlib import Path

BASE = Path(__file__).resolve().parent

def main():
    ng, npvb = 1.50, 1.48
    d = np.array([2., .76, 2.]) # mm
    x = np.linspace(-50, 50, 51)
    y = np.linspace(-50, 50, 51)
    X,Y = np.meshgrid(x,y)
    z0 = X**2/(2*1000) + Y**2/(2*1000)
    Z = z0[None,:,:] + np.r_[0,np.cumsum(d)][:,None,None]
    k = np.linspace(2*np.pi/(900e-6),2*np.pi/(800e-6),20001)
    Lref, Aref = 40., 1.
    n = np.array([1.,ng,npvb,ng,1.])
    r = (n[:-1]-n[1:])/(n[:-1]+n[1:])
    rho = np.full(k.shape,r[-1],complex)
    for j in (2,1,0):
        p = np.exp(2j*k*n[j+1]*d[j])
        rho = (r[j]+rho*p)/(1+r[j]*rho*p)
    ref = Aref*np.exp(1j*k*Lref)
    I = np.empty((len(y),len(x),len(k)),np.float32)
    for iy in range(len(y)):
        E = rho[None,:]*np.exp(2j*z0[iy,:,None]*k[None,:])
        I[iy] = np.abs(ref+E)**2
    np.savez(BASE/'mediciones_3d.npz',x=x,y=y,lambda_nm=2*np.pi/k*1e6,I=I,Lref=Lref,Aref=Aref)
    # Archivo independiente, reservado para validar (no es entrada del inverso).
    np.savez(BASE/'geometria_real.npz',Z=Z)
    print('Mediciones:',I.shape, 'archivo:',BASE/'mediciones_3d.npz')

if __name__ == '__main__':
    main()

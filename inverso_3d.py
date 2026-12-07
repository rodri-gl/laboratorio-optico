import numpy as np
import matplotlib.pyplot as plt

from pathlib import Path
import argparse

BASE = Path(__file__).resolve().parent

def reconstruir():
    ng,npvb = 1.50,1.48 # resultados independientes de la primera etapa
    with np.load(BASE/'mediciones_3d.npz') as data:
        x,y,I = data['x'],data['y'],data['I']
        k = 2*np.pi/(data['lambda_nm']*1e-6)
        Lref = float(data['Lref'])
    order = np.argsort(k)
    k = k[order]
    dk = np.mean(np.diff(k))
    if not np.allclose(np.diff(k),dk,rtol=1e-7):
        raise ValueError('Se requiere muestreo uniforme en k.')
    N = len(k)
    # Relleno con ceros: interpola el espectro, no mejora la resolución física.
    M = 4*N
    Q = 2*np.pi*np.fft.rfftfreq(M,d=dk)
    window = np.hanning(N)
    # Ventanas amplias basadas en el retardo nominal y espesores de etapa 1.
    # No se usan radios ni geometría real. Se admite sag axial de 0 a 2.55 mm.
    nominal = Lref-np.r_[0,6.,8.2496,14.2496]
    delays = np.empty((4,len(y),len(x)))
    for iy in range(len(y)):
        for ix in range(len(x)):
            s = I[iy,ix,order].astype(float)
            F = np.abs(np.fft.rfft((s-s.mean())*window,n=M))
            # Primero se localiza la reflexión frontal, fuerte y de mayor retardo primario.
            candidates = np.flatnonzero((Q>=Lref-5.1)&(Q<=Lref+.1))
            p0 = candidates[np.argmax(F[candidates])]
            # Las demás ventanas se desplazan con la reflexión frontal.
            # Priors de espesor: tolerancia de +/- 0.25 mm de camino óptico acumulado.
            for j in range(4):
                center = Q[p0]+nominal[j]-nominal[0]
                ids = np.flatnonzero(np.abs(Q-center)<.25)
                p = ids[np.argmax(F[ids])]
                if p==ids[0] or p==ids[-1]:
                    raise ValueError(f'Pico en borde de ventana: {ix},{iy},{j}')
                a,b,c = np.log(np.maximum(F[p-1:p+2],1e-300))
                offset = .5*(a-c)/(a-2*b+c)
                delays[j,iy,ix] = Lref-(Q[p]+offset*(Q[1]-Q[0]))
    Z = np.empty_like(delays)
    Z[0] = delays[0]/2
    for j,n in enumerate([ng,npvb,ng],1):
        Z[j] = Z[j-1]+(delays[j]-delays[j-1])/(2*n)
    np.savez(BASE/'reconstruccion_3d.npz',x=x,y=y,Z=Z,retardos=delays,espesores=np.diff(Z,axis=0))
    X,Y = np.meshgrid(x,y)
    A = np.column_stack([X.ravel()**2,Y.ravel()**2,X.ravel()*Y.ravel(),X.ravel(),Y.ravel(),np.ones(X.size)])
    for j,z in enumerate(Z):
        a,b,*_ = np.linalg.lstsq(A,z.ravel(),rcond=None)[0]
        print(f'Interfaz {j}: Rx={1/(2*a):.3f} mm, Ry={1/(2*b):.3f} mm')
    print('Espesores medios (mm):',np.diff(Z,axis=0).mean(axis=(1,2)))
    return x,y,Z

def graficar(x,y,Z,validar=False,mostrar=True):
    X,Y = np.meshgrid(x,y)
    fig = plt.figure(figsize=(10,7))
    ax = fig.add_subplot(projection='3d')
    for j,z in enumerate(Z):
        ax.plot_surface(X,Y,z,alpha=.65,label=f'Interfaz {j}')
    ax.set(xlabel='x (mm)',ylabel='y (mm)',zlabel='z (mm)',title='Cuatro interfaces reconstruidas')
    ax.set_box_aspect((100,100,35)) # escala vertical exagerada para visualización
    ax.invert_zaxis()
    ax.legend(); fig.tight_layout()
    fig.savefig(BASE/'reconstruccion_3d.png',dpi=180)
    if validar:
        with np.load(BASE/'geometria_real.npz') as truth:
            err = (Z-truth['Z'])*1000 # micrómetros
        print('RMSE por interfaz (um):',np.sqrt(np.mean(err**2,axis=(1,2))))
        print('Error máximo por interfaz (um):',np.max(np.abs(err),axis=(1,2)))
    if mostrar: plt.show()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--validar',action='store_true')
    parser.add_argument('--sin-ventana',action='store_true')
    args=parser.parse_args()
    graficar(*reconstruir(),validar=args.validar,mostrar=not args.sin_ventana)

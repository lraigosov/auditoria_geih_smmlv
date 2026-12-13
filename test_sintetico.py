import pandas as pd
import numpy as np
from auditar import analysis, wquant
rows=[]
for y in (2023,2026):
    for pos,inc,w in [(1,3e6,90),(2,4e6,10),(3,2e6,5),(4,1e6,40),(5,5e6,5)]:
        rows.append(dict(year=y,P6430=pos,INGLABO=inc,real=inc*(1 if y==2023 else 1.1),w=w,sm=1160000 if y==2023 else 1750905))
s,c=analysis(pd.DataFrame(rows)); assert np.isclose(c[c.universo=='todos'].aporte_total_pp.sum(),10); assert wquant([1,3,5],[1,4,1],.5)==3
assert (s[s.grupo=='publico'].cobertura==1).all()
print('OK: conciliación de descomposición, mediana ponderada y cobertura (datos sintéticos).')

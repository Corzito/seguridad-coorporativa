from Coorporativa.models import Novedad 
errores = [] 
for n in Novedad.objects.all(): 
            ubi = cam.planta.ubicacion.nombre if cam.planta and cam.planta.ubicacion_id else '-' 
            pl = cam.planta.nombre if cam.planta else '-' 
        except Exception as e: 
            errores.append((n.id, cam.id, str(e))) 
print('Errores encontrados:', len(errores)) 

# HTTPS de Airflow

Configuración instalada el 12/12/2026 en la EC2 del grupo. URL comprobada:
**https://13.184.246.194/**. No se creó una instancia ni un balanceador adicional.

Se probó el login en navegador y la simulación de renovación del certificado
terminó correctamente. El certificado emitido vence el 19/12/2026; el timer
está habilitado para renovarlo antes de que venza mientras EC2 esté encendida.

Nginx recibe HTTPS en 443 y envía las solicitudes a Airflow en
`127.0.0.1:8080`. El puerto 80 sirve el desafío ACME de Let's Encrypt y
redirige el resto a HTTPS. El security group no permite acceder a 8080 desde
Internet. El usuario `docentes` tiene rol `viewer`.

## Reproducir en la misma EC2

Estos comandos suponen que esta carpeta está copiada a
`/home/ubuntu/airflow-https` y que la IP pública sigue siendo `13.184.246.194`.
Si cambia, reemplazarla en `nginx.conf`, en los comandos del certificado y en
`AIRFLOW__API__BASE_URL` antes de continuar. Usar los puertos 80 y 443 del
security group asociado a esta EC2.

Instalar Nginx y un entorno separado para Certbot:

```bash
sudo apt-get install -y nginx python3-venv
sudo python3 -m venv /opt/airflow-certbot
sudo /opt/airflow-certbot/bin/pip install -r /home/ubuntu/airflow-https/requirements.txt
sudo mkdir -p /var/www/airflow-acme
```

Para la primera emisión, configurar primero solo HTTP; todavía no existen los
archivos del certificado que usa la configuración HTTPS:

```bash
sudo tee /etc/nginx/sites-available/airflow-tp >/dev/null <<'NGINX'
server {
    listen 80;
    server_name 13.184.246.194;
    location /.well-known/acme-challenge/ { root /var/www/airflow-acme; }
    location / { return 301 https://$host$request_uri; }
}
NGINX
sudo ln -sfn /etc/nginx/sites-available/airflow-tp /etc/nginx/sites-enabled/airflow-tp
sudo nginx -t
sudo systemctl reload nginx
sudo /opt/airflow-certbot/bin/certbot certonly --non-interactive --agree-tos --register-unsafely-without-email --preferred-profile shortlived --webroot --webroot-path /var/www/airflow-acme --ip-address 13.184.246.194 --cert-name airflow-tp
```

Let's Encrypt permite certificados para direcciones IP con el perfil de corta
duración; ver su [guía oficial de Certbot](https://letsencrypt.org/2026/03/11/shorter-certs-certbot).
La clave TLS queda en `/etc/letsencrypt`, fuera del repositorio. No copiarla al
proyecto.

En el archivo privado `/home/ubuntu/.airflow-entorno`, conservar la conexión de
RDS y las credenciales existentes y configurar estas variables:

```bash
export AIRFLOW__API__BASE_URL=https://13.184.246.194
export AIRFLOW__CORE__EXECUTION_API_SERVER_URL=http://127.0.0.1:8080/execution/
export AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_USERS=admin:admin,docentes:viewer
export AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_ALL_ADMINS=False
export FORWARDED_ALLOW_IPS=127.0.0.1
```

Si ya existen más usuarios, conservarlos al incorporar `docentes:viewer`. La
contraseña se configura en el archivo privado de SimpleAuthManager; no debe
incluirse en este documento. El endpoint de ejecución usa localhost para que
las tareas no dependan del acceso público.

Instalar la configuración definitiva y la renovación:

```bash
sudo mkdir -p /etc/systemd/system/airflow-tp@api-server.service.d
sudo install -m 644 /home/ubuntu/airflow-https/nginx.conf /etc/nginx/sites-available/airflow-tp
sudo install -m 644 /home/ubuntu/airflow-https/proxy.conf /etc/systemd/system/airflow-tp@api-server.service.d/proxy.conf
sudo install -m 644 /home/ubuntu/airflow-https/airflow-certbot-renew.service /etc/systemd/system/airflow-certbot-renew.service
sudo install -m 644 /home/ubuntu/airflow-https/airflow-certbot-renew.timer /etc/systemd/system/airflow-certbot-renew.timer
sudo nginx -t
sudo systemctl daemon-reload
sudo systemctl restart airflow-tp@api-server
sudo systemctl reload nginx
sudo systemctl enable --now airflow-certbot-renew.timer
```

El timer ejecuta `certbot renew` cuatro veces al día. Solo renueva cuando
corresponde y recarga Nginx después de una renovación exitosa.

## Comprobar

```bash
systemctl is-active nginx airflow-tp@api-server airflow-certbot-renew.timer
sudo /opt/airflow-certbot/bin/certbot renew --cert-name airflow-tp --dry-run --no-random-sleep-on-renew
```

Desde otra computadora, abrir la URL en una ventana privada, iniciar sesión
como `docentes` y consultar el DAG `recomendaciones_diarias`. La prueba no está
completa solo porque el puerto responda: también tienen que funcionar el login,
la interfaz y la consulta de corridas.

Si se detiene y vuelve a iniciar EC2, comprobar la IP antes de entregar la URL.
Si cambió, emitir un certificado para la nueva IP, actualizar la configuración
y repetir la prueba externa. El certificado anterior no cubre una IP distinta.

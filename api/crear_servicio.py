"""Recrea el servicio del grupo 8 a partir de su configuración previa.

Por defecto solo muestra el plan sin credenciales. --apply crea un servicio
nuevo; si ese nombre ya existe, informa su estado y no lo modifica. Ejecutar
con boto3 y credenciales AWS del grupo configuradas fuera del repositorio.
"""
import argparse
import json

import boto3
from botocore.exceptions import ClientError


REGION = "us-east-2"
CLUSTER = "default"
SOURCE_SERVICE = "grupo-8-2026-api"
NEW_SERVICE = "grupo-8-2026-api-v2"
REPOSITORY = "grupo-8-2026-api"
IMAGE_TAG = "2"
EXPECTED_DIGEST = "sha256:a34463afbd71f5576204b2dafa519b61e789f8839659fdcc8275173592518227"


def resumen(service):
    return {
        "nombre": service.get("serviceName"),
        "estado": service.get("status", {}).get("statusCode"),
        "endpoints": sorted({p["endpoint"] for c in service.get("activeConfigurations", [])
                             for p in c.get("ingressPaths", []) if p.get("endpoint")}),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    session = boto3.Session(region_name=REGION)
    account = session.client("sts").get_caller_identity()["Account"]
    ecs = session.client("ecs")
    prefix = f"arn:aws:ecs:{REGION}:{account}:service/{CLUSTER}/"
    try:
        existing = ecs.describe_express_gateway_service(serviceArn=prefix + NEW_SERVICE)["service"]
    except ClientError as error:
        if error.response["Error"]["Code"] not in ("ResourceNotFoundException", "ServiceNotFoundException"):
            raise
    else:
        print(json.dumps(resumen(existing), ensure_ascii=False))
        print("El servicio ya existe; no se realizaron cambios.")
        return

    old = ecs.describe_express_gateway_service(serviceArn=prefix + SOURCE_SERVICE)["service"]
    configs = old.get("activeConfigurations", [])
    if len(configs) != 1:
        raise RuntimeError("Revisar las configuraciones del servicio original antes de crear otro")
    cfg = configs[0]
    environment = [item for item in cfg["primaryContainer"].get("environment", [])
                   if item["name"] in ("DATABASE_URL", "PGPASSWORD")]
    connections = [item for item in environment if item["name"] == "DATABASE_URL"]
    if len(connections) != 1 or not connections[0].get("value"):
        raise RuntimeError("No se encontró la conexión de RDS; no se creó el servicio")
    image = session.client("ecr").describe_images(
        repositoryName=REPOSITORY, imageIds=[{"imageTag": IMAGE_TAG}])["imageDetails"][0]
    if image["imageDigest"] != EXPECTED_DIGEST:
        raise RuntimeError("La etiqueta 2 cambió; revisar la imagen antes de continuar")
    role = session.client("iam").get_role(RoleName="ecsInfrastructureRoleForExpressServices")["Role"]["Arn"]
    request = {
        "cluster": CLUSTER,
        "serviceName": NEW_SERVICE,
        "infrastructureRoleArn": role,
        "executionRoleArn": cfg["executionRoleArn"],
        "healthCheckPath": "/health",
        "cpu": "256",
        "memory": "512",
        "cpuArchitecture": "X86_64",
        "networkConfiguration": {"subnets": cfg["networkConfiguration"]["subnets"]},
        "primaryContainer": {
            "image": f"{account}.dkr.ecr.{REGION}.amazonaws.com/{REPOSITORY}@{EXPECTED_DIGEST}",
            "containerPort": 8000,
            "environment": environment,
        },
        "scalingTarget": {"minTaskCount": 1, "maxTaskCount": 1},
        "tags": [{"key": "Grupo", "value": "8"}, {"key": "Proyecto", "value": "TPMLOps"}],
    }
    print(json.dumps({"nuevo_servicio": NEW_SERVICE, "imagen": request["primaryContainer"]["image"],
                      "puerto": 8000, "health_check": "/health", "cpu": "256", "memoria_MiB": 512,
                      "tareas_minimas": 1, "tareas_maximas": 1,
                      "variables": [item["name"] for item in environment]}, ensure_ascii=False))
    if not args.apply:
        print("Plan solamente. Usar --apply para crear el servicio.")
        return
    result = ecs.create_express_gateway_service(**request)["service"]
    print(json.dumps(resumen(result), ensure_ascii=False))
    print("Después del despliegue: permitir en RDS el SG nuevo de ECS y probar los endpoints públicos.")


if __name__ == "__main__":
    try:
        main()
    except ClientError as error:
        # Los argumentos y la respuesta completa podrían incluir configuración privada.
        raise SystemExit("AWS rechazó la operación: " + error.response["Error"]["Code"])

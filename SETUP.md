# Guía de Instalación Forense

## Requisitos del Sistema

- Python 3.9+
- SO: Linux (Debian/Ubuntu/Raspberry Pi OS)
- Micrófono USB conectado
- Conexión a internet (para alertas email opcionales)

## Instalación Paso a Paso

### 1. Instalar Dependencias del Sistema

```bash
sudo apt-get update
sudo apt-get install -y \
    python3-pip \
    python3-scipy \
    ffmpeg \
    libportaudio2 \
    portaudio19-dev \
    gnupg \
    git
```

### 2. Instalar Dependencias Python

```bash
pip3 install numpy scikit-learn librosa sounddevice
```

### 3. Clonar y Configurar

```bash
git clone https://github.com/tu-usuario/sonido-monitor.git
cd sonido-monitor
```

### 4. Generar Clave GPG Forense

```bash
# Crear directorio de GPG
mkdir -p .gnupg
chmod 700 .gnupg

# Generar clave RSA-4096
gpg --homedir .gnupg --full-generate-key
```

**Parámetros recomendados:**
- Tipo: (1) RSA y RSA
- Tamaño: 4096 bits
- Validez: 3 años
- Nombre real: `Sistema Monitoreo Acustico Judicial v6.4`
- Email: tu-email@dominio.com
- Comentario: Clave forense para evidencia judicial

### 5. Exportar Clave Pública

```bash
gpg --homedir .gnupg --export --armor \
    "Sistema Monitoreo Acustico Judicial" \
    > auditoria/clave_publica_sistema.asc
```

### 6. Configurar Email (Opcional)

```bash
# Crear directorio de configuración
mkdir -p sistema/config
chmod 700 sistema/config

# Crear archivo de credenciales
cat > sistema/config/gmail.env << 'EOF'
EMAIL_ORIGEN=tu-email@gmail.com
EMAIL_PASSWORD=tu-app-password-de-16-caracteres
EMAIL_DESTINO=alertas@tudominio.com
EOF

chmod 600 sistema/config/gmail.env
```

**Nota:** Para Gmail, generar una "App Password" en:
Google Account → Security → 2-Step Verification → App passwords

### 7. Verificar Instalación

```bash
# Verificar integridad del sistema
python3 auditoria/verificar_integridad.py
```

Debe mostrar:
- Corpus fundacional verificado
- Sistema 100% auditable
- Clave GPG operativa

### 8. Iniciar Monitoreo

```bash
cd sistema
python3 monitor_ml.py
```

## Solución de Problemas

### Error: No module named 'sounddevice'

```bash
sudo apt-get install libportaudio2 portaudio19-dev
pip3 install sounddevice
```

### Error: GPG no encuentra clave

```bash
# Verificar claves disponibles
gpg --homedir .gnupg --list-keys

# Si no hay claves, regenerar siguiendo paso 4
```

### Error: Permiso denegado en micrófono

```bash
# Agregar usuario al grupo audio
sudo usermod -a -G audio $USER
# Cerrar sesión y volver a iniciar
```

## Verificación Forense Post-Instalación

```bash
# 1. Verificar hashes del sistema
python3 auditoria/verificar_integridad.py

# 2. Verificar firma GPG
gpg --homedir .gnupg --list-keys

# 3. Verificar modelo ML
python3 -c "
import pickle
with open('sistema/detector_ml/modelo_v6_4_fundacional.pkl', 'rb') as f:
    m = pickle.load(f)
    print(f'Modelo v{m.get(\"version\", \"N/A\")} cargado OK')
    print(f'F1-Score: {m.get(\"f1_mean\", 0):.4f}')
"
```

## Estructura Final

```
sonido-monitor/
├── .gnupg/              # Claves GPG (protegido)
├── auditoria/           # Verificación forense
├── entrenamiento/       # Corpus fundacional
├── sistema/             # Código de producción
│   ├── config/          # Credenciales (protegido)
│   ├── logs/            # Logs operativos
│   └── tmp/             # Temporales
└── evidencia/           # Evidencia capturada
```

## Soporte

Para reportes de auditoría o verificación pericial:
- Ejecutar: `python3 auditoria/verificar_integridad.py`
- Revisar: `auditoria/clave_publica_sistema.asc`

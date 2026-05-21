import os
from e2b import Template

def build_ai_manus_template():
    api_key = os.getenv("E2B_API_KEY")
    if not api_key:
        print("Error: E2B_API_KEY tidak ditemukan.")
        return

    print("Membangun template E2B untuk ai-manus secara manual...")
    
    # Gunakan path manusE2b yang sudah di-clone
    os.chdir('/home/ubuntu/manusE2b/sandbox')
    
    builder = (
        Template()
        .from_ubuntu_image('22.04')
        .set_workdir('/app')
        .set_user('root') # Gunakan root untuk kemudahan instalasi dan eksekusi
        .set_envs({
            'DEBIAN_FRONTEND': 'noninteractive',
            'HOSTNAME': 'sandbox',
        })
        .apt_install([
            'sudo', 'bc', 'curl', 'wget', 'gnupg', 'software-properties-common',
            'xvfb', 'x11vnc', 'xterm', 'socat', 'supervisor', 'websockify',
            'python3.10', 'python3.10-venv', 'python3.10-dev', 'python3-pip',
            'nodejs', 'chromium-browser', 'fonts-noto-cjk', 'fonts-noto-color-emoji',
            'locales'
        ])
        .run_cmd('update-alternatives --install /usr/bin/python3 python3 /usr/bin/python3.10 1')
        .run_cmd('pip3 install uv')
        
        # Salin semua file yang diperlukan untuk runtime sandbox
        .copy_items([
            {'src': 'pyproject.toml', 'dest': '/app/pyproject.toml'},
            {'src': 'app', 'dest': '/app/app'},
            {'src': 'start.sh', 'dest': '/app/start.sh'},
            {'src': 'supervisord.conf', 'dest': '/app/supervisord.conf'}
        ])
        
        .run_cmd('cd /app && uv sync --no-dev')
        .set_start_cmd('bash /app/start.sh')
    )

    print("Membangun template di cloud E2B...")
    try:
        # Gunakan API Key langsung di build jika diperlukan
        template = builder.build(
            name='ai-manus-sandbox',
            api_key=api_key
        )
        print(f"Template berhasil dibangun! ID: {template.template_id}")
    except Exception as e:
        print(f"Gagal membangun template: {str(e)}")

if __name__ == "__main__":
    build_ai_manus_template()

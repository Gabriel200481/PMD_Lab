import os
import requests
import zipfile
import shutil
import pandas as pd
import subprocess
import xml.etree.ElementTree as ET
import numpy as np

# --- CONFIGURAÇÃO ---
# Caminho para o executável do PMD e para o ruleset.
PMD_EXECUTABLE_PATH = os.path.abspath("ferramenta_pmd/pmd-bin-7.2.0/bin/pmd.bat")
RULESET_PATH = os.path.abspath("meu_ruleset.xml")

# --- FUNÇÕES AUXILIARES ---

def _find_java_source_directories(root_path: str) -> list[str]:
    """Varre e retorna uma lista de todos os diretórios com código-fonte Java."""
    print("  Buscando diretórios com código-fonte .java...")
    source_dirs = []
    for dirpath, _, filenames in os.walk(root_path):
        path_parts = dirpath.lower().replace("\\", "/").split('/')
        if 'test' in path_parts or any(p.startswith('.') for p in path_parts):
            continue
        if any(fname.endswith('.java') for fname in filenames):
            source_dirs.append(dirpath)
    if source_dirs:
        print(f"  Encontrado(s) {len(source_dirs)} diretório(s) com código-fonte Java.")
    return source_dirs

def _download_and_unzip_repo(repo_info: dict, download_dir: str) -> str | None:
    """Baixa o repositório como um arquivo ZIP e o extrai."""
    repo_full_name = repo_info['repository']
    default_branch = repo_info['default_branch']
    zip_url = f"https://github.com/{repo_full_name}/archive/refs/heads/{default_branch}.zip"
    zip_path = os.path.join(download_dir, f"{repo_full_name.split('/')[1]}.zip")
    try:
        response = requests.get(zip_url, timeout=180)
        response.raise_for_status()
        with open(zip_path, 'wb') as f: f.write(response.content)
        print(f"  Extraindo arquivo ZIP...")
        with zipfile.ZipFile(zip_path, 'r') as zip_ref: zip_ref.extractall(download_dir)
        extracted_folder_name = f"{repo_full_name.split('/')[1]}-{default_branch}"
        return os.path.join(download_dir, extracted_folder_name)
    except Exception as e:
        print(f"  ERRO no download/extração: {e}")
        return None
    finally:
        if os.path.exists(zip_path): os.remove(zip_path)

def _run_pmd_analysis_on_module(module_path: str, report_file_path: str) -> bool:
    """Executa o PMD para um módulo específico e salva o resultado em um XML."""
    print(f"    -> Analisando módulo com PMD: {os.path.basename(module_path)}")

    if not os.path.exists(PMD_EXECUTABLE_PATH):
        print(f"  ERRO CRÍTICO: PMD não encontrado em '{PMD_EXECUTABLE_PATH}'. Verifique o caminho.")
        return False

    command = [
        PMD_EXECUTABLE_PATH,
        "-d", os.path.abspath(module_path),
        "-f", "xml",
        "-R", RULESET_PATH,
        "-reportfile", os.path.abspath(report_file_path)
    ]

    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False, encoding='utf-8')
        if result.returncode not in [0, 4]:
             print(f"    -> ERRO ao executar o PMD (código de saída {result.returncode}).")
             if result.stderr: print(f"      {result.stderr.strip()}")
             return False
        return True
    except Exception as e:
        print(f"  ERRO inesperado no subprocesso do PMD: {e}")
        return False

def _process_pmd_results(pmd_results_dir: str) -> dict | None:
    """Processa todos os arquivos XML gerados pelo PMD para um repositório."""
    coupling_values, dit_values, wmc_values = [], [], []

    for root, _, files in os.walk(pmd_results_dir):
        for file in files:
            if file.endswith(".xml"):
                try:
                    tree = ET.parse(os.path.join(root, file))
                    xml_root = tree.getroot()
                    ns = {'pmd': 'http://pmd.sourceforge.net/report/2.0.0'}
                    
                    for violation in xml_root.findall('.//pmd:violation', ns):
                        rule = violation.get('rule')
                        description = violation.text.strip()
                        
                        if rule == 'CouplingBetweenObjects':
                            coupling_values.append(int(description.split()[3]))
                        elif rule == 'DeeplyInheritedClass':
                            dit_values.append(int(description.split()[-1]))
                        elif rule == 'CyclomaticComplexity':
                            wmc_values.append(int(description.split()[-1].replace('.', '')))
                except ET.ParseError:
                    print(f"  AVISO: Falha ao fazer parse do XML: {file}")

    if not coupling_values and not dit_values and not wmc_values:
        print("  AVISO: Nenhuma métrica foi extraída dos relatórios PMD.")
        return None

    print(f"  Processando métricas PMD...")
    return {
        'cbo_mean': np.mean(coupling_values) if coupling_values else 0, 'cbo_median': np.median(coupling_values) if coupling_values else 0, 'cbo_std': np.std(coupling_values) if coupling_values else 0,
        'dit_mean': np.mean(dit_values) if dit_values else 0, 'dit_median': np.median(dit_values) if dit_values else 0, 'dit_std': np.std(dit_values) if dit_values else 0,
        'wmc_mean': np.mean(wmc_values) if wmc_values else 0, 'wmc_median': np.median(wmc_values) if wmc_values else 0, 'wmc_std': np.std(wmc_values) if wmc_values else 0
    }

def _cleanup(path: str):
    """Remove um diretório e seu conteúdo."""
    if os.path.exists(path):
        shutil.rmtree(path, ignore_errors=True)

# --- FUNÇÃO PRINCIPAL DO MÓDULO ---

def analisar_repositorio(repo_info: dict, base_repos_dir: str, base_pmd_results_dir: str) -> dict | None:
    """Orquestra a análise de um único repositório usando PMD."""
    repo_name_only = repo_info['repository'].split('/')[1]
    repo_pmd_output_path = os.path.join(base_pmd_results_dir, repo_name_only)
    
    extracted_repo_root_path = None
    try:
        extracted_repo_root_path = _download_and_unzip_repo(repo_info, base_repos_dir)
        if not extracted_repo_root_path: return None

        java_source_dirs = _find_java_source_directories(extracted_repo_root_path)
        if not java_source_dirs:
            print("  AVISO: Nenhum diretório com código-fonte .java foi encontrado.")
            return None
        
        _cleanup(repo_pmd_output_path)
        os.makedirs(repo_pmd_output_path, exist_ok=True)
        
        for i, module_path in enumerate(java_source_dirs):
            report_file = os.path.join(repo_pmd_output_path, f"module_{i}_report.xml")
            _run_pmd_analysis_on_module(module_path, report_file)
        
        return _process_pmd_results(repo_pmd_output_path)
        
    finally:
        if extracted_repo_root_path:
            _cleanup(extracted_repo_root_path)

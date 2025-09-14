import os
from github import Github, Auth
from dotenv import load_dotenv
from scripts.coletor_github import coletar_dados_processo
from scripts.analisador_repo import analisar_repositorio
from scripts.agregador_dados import salvar_resultados_csv

# --- CONFIGURAÇÃO ---

GITHUB_TOKEN = input("Digite seu GitHub Token: ").strip()

# Diretórios do projeto
OUTPUT_DIR = "output"
REPOS_DIR = "repos_extraidos"
PMD_RESULTS_DIR = "resultados_pmd"
FINAL_CSV_PATH = os.path.join(OUTPUT_DIR, "repositorios_metricas.csv")

# Quantidade de repositórios a analisar
LIMIT = 1000 # Altere para 1000 para a análise completa

def setup_environment():
    """Cria os diretórios necessários para a execução do script."""
    print("Configurando o ambiente...")
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(REPOS_DIR, exist_ok=True)
    os.makedirs(PMD_RESULTS_DIR, exist_ok=True)

def main():
    """Função principal que orquestra todo o processo."""
    if not GITHUB_TOKEN:
        print("ERRO: Token do GitHub não encontrado. Verifique seu arquivo .env.")
        return
        
    setup_environment()
    
    # ETAPA 1: Coletar dados do GitHub
    auth = Auth.Token(GITHUB_TOKEN)
    g = Github(auth=auth)
    repos_data = coletar_dados_processo(g, limit=LIMIT)
    
    if not repos_data:
        print("Coleta de dados do GitHub não retornou repositórios. Encerrando.")
        return

    all_repo_results = []
    
    # ETAPA 2: Analisar cada repositório
    for repo_info in repos_data:
        print(f"\n--- Processando: {repo_info['repository']} ---")
        
        # O analisador agora usa PMD internamente
        quality_metrics = analisar_repositorio(repo_info, REPOS_DIR, PMD_RESULTS_DIR)
        
        # Adiciona sempre o repositório à lista, com ou sem métricas
        final_data = {**repo_info}
        if 'default_branch' in final_data:
            del final_data['default_branch']

        if quality_metrics:
            final_data.update(quality_metrics)
            print(f"--- Análise de {repo_info['repository']} concluída com SUCESSO! ---")
        else:
            # Preenche com nulos se a análise falhar, para manter o registro no CSV
            metric_keys = ['cbo_mean', 'cbo_median', 'cbo_std', 'dit_mean', 'dit_median', 'dit_std', 'wmc_mean', 'wmc_median', 'wmc_std']
            for key in metric_keys:
                final_data[key] = None
            print(f"--- Falha na análise de {repo_info['repository']}. Registrando com métricas nulas. ---")

        all_repo_results.append(final_data)

    # ETAPA 3: Salvar os resultados consolidados
    final_df = salvar_resultados_csv(all_repo_results, FINAL_CSV_PATH)
    if final_df is not None:
        print("\n--- Resultado Final ---")
        print(final_df)

if __name__ == "__main__":
    main()

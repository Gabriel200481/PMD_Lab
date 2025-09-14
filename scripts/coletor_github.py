import os
from datetime import datetime, timezone
from github import Github, GithubException

def _calculate_repo_age_years(created_at):
    """Calcula a idade de um repositório em anos."""
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    return (now - created_at).days / 365.25

def _count_releases(repo):
    """Conta o número de releases de um repositório."""
    try:
        return repo.get_releases().totalCount
    except GithubException:
        return 0

def coletar_dados_processo(g: Github, limit: int) -> list:
    """Busca os repositórios Java mais populares e extrai suas métricas de processo."""
    print(f"Buscando os {limit} repositórios Java mais populares no GitHub...")
    query = "language:java sort:stars"
    try:
        repos = g.search_repositories(query=query)
    except GithubException as e:
        print(f"Erro ao buscar repositórios na API do GitHub: {e}")
        return []

    repositorios_processados = []
    print("Coletando métricas de processo...")
    count = 0
    for repo in repos:
        if count >= limit:
            break
        print(f"  - Coletando dados de: {repo.full_name} ({count + 1}/{limit})")
        
        repo_info = {
            'repository': repo.full_name,
            'default_branch': repo.default_branch,
            'stars': repo.stargazers_count,
            'age_years': _calculate_repo_age_years(repo.created_at),
            'releases': _count_releases(repo)
        }
        repositorios_processados.append(repo_info)
        count += 1
        
    return repositorios_processados

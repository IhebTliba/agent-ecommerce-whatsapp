-- Active pgvector : le type "vector" et la recherche des voisins les plus proches
CREATE EXTENSION IF NOT EXISTS vector;

-- Active la recherche approximative de texte (fautes de frappe, mots proches)
CREATE EXTENSION IF NOT EXISTS pg_trgm;
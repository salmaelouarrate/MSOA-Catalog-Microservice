# Contrat d'API — Service Catalog

- Responsable : Salma
- URL de base : http://localhost:8082
- Format : JSON (UTF-8)
- Version courante : 2.1.0
- Documentation interactive : http://localhost:8082/docs

# 1. Contrat rétrocompatible v1

| Opération | Méthode | Endpoint | Succès |
|---|---|---|---|
| Liste des produits | GET | /products | 200 |
| Produit par ID | GET | /products/{product_id} | 200 |
| Liste des produits versionnée | GET | /api/v1/products | 200 |
| Produit par ID versionné | GET | /api/v1/products/{product_id} | 200 |

## Schéma v1

| Champ | Type | Obligatoire |
|---|---|---|
| id | integer | oui |
| name | string | oui |
| category | string | oui |
| price | number | oui |
| image | string | oui |
| description | string | oui |

# 2. Contrat avec devises v2

| Opération | Méthode | Endpoint | Succès |
|---|---|---|---|
| Liste des produits | GET | /api/v2/products | 200 |
| Produit par ID | GET | /api/v2/products/{product_id} | 200 |

## Schéma v2

| Champ | Type | Obligatoire |
|---|---|---|
| id | integer | oui |
| name | string | oui |
| category | string | oui |
| price.amount | number | oui |
| price.currency | string ISO-4217 | oui |
| image | string | oui |
| description | string | oui |

# 3. Participation au Saga Pattern — Problem 2

Le service Catalog participe au processus Saga en fournissant
une opération de validation des informations d'un produit.

## Endpoint de validation

| Opération | Méthode | Endpoint | Succès |
|---|---|---|---|
| Validation d'un produit pour Saga | POST | /api/saga/products/{product_id}/validate | 200 |

### Requête JSON

    {
      "expected_price": 8499,
      "expected_currency": "MAD"
    }

### Réponse en cas de succès

    {
      "validated": true,
      "product_id": 1,
      "product_name": "Lenovo ThinkPad E14",
      "price": 8499,
      "currency": "MAD",
      "message": "Product validated successfully for Saga"
    }

## Règles de validation

- Vérifier l'existence du produit.
- Comparer le prix attendu avec le prix enregistré.
- Vérifier la devise.
- Retourner 200 OK si les informations correspondent.
- Retourner 404 Not Found si le produit n'existe pas.
- Retourner 409 Conflict si le prix ou la devise ne correspond pas.

Cette opération est en lecture seule. Elle ne modifie pas les données
du catalogue. Aucune transaction compensatoire n'est nécessaire
dans Catalog pour cette validation.

Les opérations de compensation des autres services restent sous
la responsabilité de l'orchestrateur Saga.

# 4. Gestion des erreurs

| Code | Signification |
|---|---|
| 404 Not Found | Produit inexistant |
| 409 Conflict | Prix ou devise incompatible avec la requête Saga |
| 422 Unprocessable Entity | Paramètre ou corps de requête invalide |
| 500 Internal Server Error | Erreur interne inattendue |

# 5. Stratégie d'évolution

Le champ v1 price reste numérique. La structure objet est réservée
aux endpoints v2.

Cette séparation garantit la rétrocompatibilité avec les anciens clients.
Les nouveaux clients utilisent price.amount et price.currency.
Les anciens clients peuvent continuer à utiliser la version v1.

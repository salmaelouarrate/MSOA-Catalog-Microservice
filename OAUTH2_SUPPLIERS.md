# OAuth 2.0 – External Supplier Access

## 1. OAuth Flow

Catalog acts as an OAuth 2.0 Resource Server.

External suppliers use the Client Credentials Grant to obtain access tokens from the Authorization Server. They send the access token in the HTTP Authorization header:

Authorization: Bearer <access_token>

Catalog validates the JWT signature using the Authorization Server public key. It also validates the issuer, audience, expiration time and required claims.

Catalog does not issue tokens or store external client secrets.

## 2. Supplier Scopes

| Scope | Permission |
|---|---|
| catalog:products:create | Create products |
| catalog:products:update | Update products owned by the supplier |

## 3. Supplier Ownership

Each supplier token must contain a supplier_id claim.

When creating a product, Catalog stores the supplier_id from the validated token.

When updating a product, Catalog checks that:
- The client has catalog:products:update.
- The product belongs to the supplier identified by supplier_id.

A supplier cannot update another supplier's products.

## 4. Security Restrictions

- Missing or invalid token: HTTP 401.
- Missing required scope: HTTP 403.
- Product not owned by the supplier: HTTP 404.
- ADMIN role retains administrative permissions.

## 5. Verification

The following tests were performed:

| Test | Expected result |
|---|---|
| Supplier A creates a product | Success |
| Supplier A updates its own product | Success |
| Supplier B updates Supplier A's product | HTTP 404 |
| Supplier C creates without create scope | HTTP 403 |
| Request without a token | HTTP 401 |

Product creation and updates were verified in PostgreSQL. Kafka event publication was also verified after connecting the Catalog test container to the shared Docker network.

## 6. Required JWT Claims

- iss: auth-service
- aud: msoa-api
- sub: OAuth client identifier
- iat: issued-at timestamp
- exp: expiration timestamp
- scope: granted permissions
- supplier_id: supplier ownership identifier
- role: client role

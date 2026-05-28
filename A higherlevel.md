## 1. Overall System Architecture
 
```
┌───────────────────────────────────────────────────────────────────────────────┐
│                            CLIENT LAYER                                       │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐              │
│  │  Dealership 1   │  │  Dealership 2   │  │  Dealership N   │              │
│  │  React/Next.js  │  │  React/Next.js  │  │  React/Next.js  │              │
│  └────────┬────────┘  └────────┬────────┘  └────────┬────────┘              │
│           │                    │                    │                        │
│           └────────────────────┼────────────────────┘                        │
│                                │                                             │
└────────────────────────────────┼─────────────────────────────────────────────┘
                                 │ HTTPS
                    ┌────────────▼──────────────┐
                    │   Load Balancer / CDN     │
                    │   (Cloudflare)            │
                    └────────────┬──────────────┘
                                 │
┌────────────────────────────────▼──────────────────────────────────────────────┐
│                      API GATEWAY LAYER                                        │
│  • JWT Token Validation                                                      │
│  • Tenant ID Extraction                                                      │
│  • Rate Limiting (per tenant)                                                │
│  • Request Routing                                                           │
└────────────────────────────────┬──────────────────────────────────────────────┘
                                 │
┌────────────────────────────────▼──────────────────────────────────────────────┐
│                    FASTAPI APPLICATION LAYER                                 │
│  ┌────────────────────────────────────────────────────────────────────────┐  │
│  │ Core Services:                                                         │  │
│  │ • Vehicle Management         • Customer Management                     │  │
│  │ • Inventory Tracking         • Sales & Transactions                   │  │
│  │ • Analytics & Reporting      • Authentication & Authorization         │  │
│  └────────────────────────────────────────────────────────────────────────┘  │
│                                                                              │
│  ┌────────────────────────────────────────────────────────────────────────┐  │
│  │ AI/ML Services:                                                        │  │
│  │ • Semantic Search (Pinecone)                                           │  │
│  │ • Knowledge Hub Management   • Model Training Pipeline                │  │
│  │ • Customer Recommendations  • Vector Embeddings                        │  │
│  └────────────────────────────────────────────────────────────────────────┘  │
│                                                                              │
│  ┌────────────────────────────────────────────────────────────────────────┐  │
│  │ Middleware Stack:                                                      │  │
│  │ • TenantContextMiddleware (extract & validate tenant)                  │  │
│  │ • AuthMiddleware (JWT validation)                                      │  │
│  │ • RateLimitMiddleware (per-tenant limits)                              │  │
│  │ • ErrorHandlingMiddleware (consistent error responses)                │  │
│  └────────────────────────────────────────────────────────────────────────┘  │
└────────────┬──────────────────────────────┬──────────────┬──────────────┬────┘
             │                              │              │              │
    ┌────────▼──────┐            ┌─────────▼──┐    ┌──────▼──┐    ┌─────▼─────┐
    │  PostgreSQL   │            │  Pinecone  │    │  Redis  │    │   AWS S3  │
    │   (Primary    │            │ (Vectors)  │    │ (Cache) │    │ (Images)  │
    │    Data)      │            │            │    │         │    │           │
    └────────┬──────┘            └─────────┬──┘    └────┬────┘    └─────┬─────┘
             │                              │           │               │
             └──────────────────────────────┼───────────┼───────────────┘
                                            │
```
 
---



```

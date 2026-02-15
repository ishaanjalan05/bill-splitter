---
title: Design Doc

---

# Design Doc
#### Architecture Overview
##### System Diagram:
![System Diagram](./System%20Diagram.svg)
##### Sequence Diagram – Import Receipt
![Import Receipt Sequence](./Sequence%20Diagrams%20(Import%20Receipts).svg)
##### Sequence Diagram – Load Bill
![Load Bill Sequence](./Sequence%20Diagrams%20(Load%20bill).svg)
##### Sequence Diagrams - Claim item
![Claim item Sequence](./Sequence%20Diagrams%20(Claim%20item).svg)

---

#### State Model
![State Model](./State%20Model.svg)

---

#### Data Model (Schema)
GraphQL Schema
```graphql
type User {
  id: UUID!
  username: String!
  displayName: String!
  email: String!
  dietaryPrefs: [String!]!
  autoApproveThreshold: Decimal!
}

type Session {
  id: UUID!
  name: String!
  inviteCode: String!
  leader: User!
  status: SessionStatus!
  taxRate: Decimal!
  tipPercent: Decimal!
  members: [SessionMember!]!
  items: [BillItem!]!
  receipt: Receipt
  payments: [Payment!]!
  # Computed
  totalAmount: Decimal!
  createdAt: DateTime!
}

enum SessionStatus {
  WAITING
  PROCESSING
  OPEN
  LOCKED
  SETTLED
}

type SessionMember {
  id: UUID!
  user: User!
  role: MemberRole!
  isOnline: Boolean!
  lastSeen: DateTime!
  agentActive: Boolean!
  claims: [ItemClaim!]!
  payment: Payment
  shareTotal: Decimal!
}

type BillItem {
  id: UUID!
  name: String!
  normalizedName: String
  price: Decimal!
  quantity: Int!
  isShared: Boolean!
  lockedBy: User
  lockedAt: DateTime
  version: Int!
  claims: [ItemClaim!]!
  availableQuantity: Int!
  aliasSuggestions: [ItemAlias!]!
}

type ItemClaim {
  id: UUID!
  item: BillItem!
  member: SessionMember!
  shareFraction: Decimal!
  status: ClaimStatus!
  decidedBy: String!
}

enum ClaimStatus {
  PENDING
  ACCEPTED
  REJECTED
  AGENT_ACCEPTED
  AGENT_REJECTED
}

type Receipt {
  id: UUID!
  imageUrl: String!
  jobStatus: JobStatus!
}

type ItemAlias {
  id: UUID!
  ocrText: String!
  canonicalName: String!
  similarityScore: Float!
  confirmed: Boolean!
}

type Payment {
  id: UUID!
  subtotal: Decimal!
  taxAmount: Decimal!
  tipAmount: Decimal!
  total: Decimal!
  status: PaymentStatus!
}
```
Mutations
```graphql
type Mutation {
  createSession(name: String!): Session!
  joinSession(inviteCode: String!): SessionMember!
  uploadReceipt(sessionId: UUID!, image: Upload!): Receipt!
  claimItem(itemId: UUID!, version: Int!): ItemClaim!
  releaseItem(itemId: UUID!, version: Int!): BillItem!
  updateTaxAndTip(sessionId: UUID!, taxRate: Decimal, tipPercent: Decimal): Session!
  confirmPayment(sessionId: UUID!): Payment!
  confirmAlias(aliasId: UUID!): ItemAlias!
  rejectAlias(aliasId: UUID!): Boolean!
}
```

---

#### API Design
**1. Simple Actions**
*Format: REST*
```
POST /api/sessions/
POST /api/sessions/{id}/join/
POST /api/sessions/{id}/upload-receipt/
PATCH /api/sessions/{id}/
POST /api/payments/
```
**Reason**
These are simple, one-off operations that don't require flexible queries of nested data. REST is well-suited for this approach.

**2. Fetching Nested Data**
*Format: GraphQL*
```graphql
query GetSession($code: String!) {
  session(inviteCode: $code) {
    name
    status
    taxRate
    tipPercent
    leader { displayName }
    members {
      user { displayName }
      isOnline
      agentActive
      shareTotal
    }
    items {
      name
      normalizedName
      price
      quantity
      lockedBy { username }
      version
      claims {
        member { user { displayName } }
        shareFraction
        status
      }
      aliasSuggestions {
        canonicalName
        similarityScore
      }
    }
    payments {
      member { user { displayName } }
      total
      status
    }
  }
}
```
**Reason**
These data structures are deeply nested, and GraphQL can obtain all the structures in a single request, making it more suitable for the requirements.

**3. Realtime Updates**
*Format: WebSocket*
```
WS  /ws/bill/{billId}/

TYPE: CONNECTED
TYPE: ITEM_CREATED
TYPE: ITEM_UPDATED        
TYPE: JOB_PROGRESS
```
**Reason**
Real-time updates require the server to actively push them. REST and GraphQL are both request-response models, which cannot achieve this behavior, so we use WebSocket.

---

#### Failure Scenarios
##### 1. Two users claim the same item at the same time
When User A and User B click on the same item almost simultaneously, if there is no back-end atomic operation, it may result in both sides show success. The system should use locks in Django Postgres transactions to ensure that only one request succeeds. The failed party returns the latest authoritative item status and broadcasts ITEM_UPDATED through WebSocket, causing all clients to immediately converge to a consistent view.

##### 2. Repeated clicking leads to duplicate claims
When a user quickly and continuously clicks on a Claim, the backend may receive multiple identical requests, resulting in the same user generating multiple duplicate claim records for the same dish. To avoid this situation, the front end should immediately disable the button after clicking to prevent repeated submissions. Meanwhile, the back end generates a unique request_id as an idempotent identifier for each request and sets unique constraints in the database (such as unique(bill_item_id, member_id)) to ensure that the same user can only claim the same dish once. Even if duplicate requests arrive, the database will only be successfully written once. The remaining requests return the current latest status and broadcast the update through WebSocket, thus ensuring the final consistency of the system.

##### 3. When webSocket disconnection, user may not receive the latest claim updates from others.
When a user's network is unstable or the WebSocket is disconnected, they may not receive the latest claim updates from others. As a result, the bill status displayed on the interface will become outdated. For instance, vegetables that have already been taken by someone else may still show claimed. To solve this problem, the system will automatically attempt to reconnect after the WebSocket disconnects. Once the reconnection is successful, the front end will request the complete bill data again to ensure the latest authoritative status is obtained. Meanwhile, the backend increments the version field each time it is updated. If the client detects that the versions are not continuous, it will also actively trigger a full refresh to ensure the final consistency of the data.

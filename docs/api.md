# WarehouseQ API v1

The API is available at `http://127.0.0.1:5000/api/v1` when Flask is running locally. Requests with a body must use JSON.

The examples below show the API's response shape. Before submitting, run the Postman collection and replace example IDs and timestamps with the real responses from that run.

## Endpoints

| Method and path | Purpose |
| --- | --- |
| `GET /services` | List active services |
| `PATCH /services/{service_id}` | Rename a service or change whether it accepts new tickets |
| `GET /tickets` | List tickets by status and optional service, with pagination |
| `POST /tickets` | Join a service queue with one or more items |
| `GET /tickets/{ticket_id}` | Read a ticket and its items |
| `GET /tickets/{ticket_id}/items` | List a ticket's items and quantities |
| `PATCH /tickets/{ticket_id}` | Change a ticket's status |
| `DELETE /tickets/{ticket_id}` | Delete a ticket |
| `POST /services/{service_id}/call-next` | Call the next waiting ticket for a service |
| `GET /reports/no-shows?day=YYYY-MM-DD` | Count no-shows by service for a Manila calendar day |

## Response conventions

Ticket statuses in API requests and responses are lowercase:

| API status | Meaning |
| --- | --- |
| `waiting` | Waiting in the service queue |
| `called` | Staff is processing the ticket |
| `served` | The request is completed |
| `no-show` | The driver did not respond |
| `left` | The driver left before service |

Errors use one JSON shape. Field-level validation errors include `errors`:

```json
{
  "title": "Invalid ticket.",
  "status": 422,
  "errors": {
    "email": "Enter a valid email address."
  }
}
```

The API returns JSON errors for `400`, `404`, `405`, and `500` responses.

## Services

### `GET /services`

Lists active services. This endpoint has no query parameters.

**Example response — `200 OK`**

```json
[
  {
    "id": 2,
    "name": "To Ship",
    "avg_minutes": 10,
    "is_active": true
  }
]
```

Using an unsupported method on `/services` returns `405 Method Not Allowed`:

```json
{
  "title": "Method Not Allowed",
  "status": 405
}
```

### `PATCH /services/{service_id}`

Updates a service. Include at least one of `name` (non-empty, at most 80 characters) or `is_active` (boolean). Inactive services are omitted from `GET /services` and cannot receive new tickets.

**Example request**

```http
PATCH /api/v1/services/2
Content-Type: application/json
```

```json
{
  "name": "To Ship",
  "is_active": true
}
```

**Example response — `200 OK`**

```json
{
  "id": 2,
  "name": "To Ship",
  "avg_minutes": 10,
  "is_active": true
}
```

An empty name returns `422 Unprocessable Entity`:

```json
{
  "title": "Invalid service change.",
  "status": 422,
  "errors": {
    "name": "Required, up to 80 characters."
  }
}
```

An unknown service returns `404 Not Found`:

```json
{
  "title": "Not Found",
  "status": 404
}
```

A name already used by another service returns `409 Conflict`:

```json
{
  "title": "A service with that name already exists.",
  "status": 409
}
```

## Tickets

### `GET /tickets`

Lists a page of tickets. Query parameters:

| Parameter | Default | Description |
| --- | --- | --- |
| `status` | `waiting` | One of `waiting`, `called`, `served`, `no-show`, or `left` |
| `service_id` | All services | Optional positive integer |
| `limit` | `20` | Page size, clamped to 1–100 |
| `offset` | `0` | Number of matching rows to skip; negative values are treated as 0 |

**Example request**

```http
GET /api/v1/tickets?status=waiting&service_id=2&limit=20&offset=0
```

**Example response — `200 OK`**

```json
{
  "items": [
    {
      "id": 57,
      "status": "waiting",
      "service_id": 2,
      "service": "To Ship",
      "position": 1,
      "in_line": 2,
      "created_at": "2026-12-01T14:15:02+00:00",
      "called_at": null,
      "items": [
        {
          "item_name": "Pallets",
          "quantity": 2
        }
      ]
    }
  ],
  "total": 2,
  "limit": 20,
  "offset": 0
}
```

An unknown status or a non-integer query parameter returns `400 Bad Request`:

```json
{
  "title": "Unknown status 'queued'.",
  "status": 400
}
```

### `POST /tickets`

Creates a waiting ticket. The email identifies an active driver account; a driver account is created if needed. At least one item is required.

**Example request**

```http
POST /api/v1/tickets
Content-Type: application/json
```

```json
{
  "name": "Ana Driver",
  "email": "ana@example.test",
  "service_id": 2,
  "items": [
    {
      "item_name": "Pallets",
      "quantity": 2
    }
  ]
}
```

**Example response — `201 Created`**

The response includes a `Location` header such as `/api/v1/tickets/57`.

```json
{
  "id": 57,
  "status": "waiting",
  "service_id": 2,
  "service": "To Ship",
  "position": 1,
  "in_line": 1,
  "created_at": "2026-12-01T14:15:02+00:00",
  "called_at": null,
  "items": [
    {
      "item_name": "Pallets",
      "quantity": 2
    }
  ]
}
```

An invalid email, service, or item returns `422 Unprocessable Entity` with field errors. A body that is not a JSON object returns `400 Bad Request`.

**Example error — `422 Unprocessable Entity`**

```json
{
  "title": "Invalid ticket.",
  "status": 422,
  "errors": {
    "email": "Enter a valid email address.",
    "service_id": "No such service.",
    "items": "Provide at least one item."
  }
}
```

### `GET /tickets/{ticket_id}`

Returns one ticket, its queue position when waiting, and its items.

**Example request:** `GET /api/v1/tickets/57`

**Example response — `200 OK`**

The response has the same ticket shape as `POST /tickets`, including the `items` array:

```json
{
  "id": 57,
  "status": "waiting",
  "service_id": 2,
  "service": "To Ship",
  "position": 1,
  "in_line": 1,
  "created_at": "2026-12-01T14:15:02+00:00",
  "called_at": null,
  "items": [
    {
      "item_name": "Pallets",
      "quantity": 2
    }
  ]
}
```

An unknown ID returns `404 Not Found`:

```json
{
  "title": "Not Found",
  "status": 404
}
```

### `GET /tickets/{ticket_id}/items`

Lists the item names and quantities for one ticket.

**Example request:** `GET /api/v1/tickets/57/items`

**Example response — `200 OK`**

```json
{
  "ticket_id": 57,
  "items": [
    {
      "item_name": "Pallets",
      "quantity": 2
    }
  ]
}
```

An unknown ticket ID returns `404 Not Found`:

```json
{
  "title": "Not Found",
  "status": 404
}
```

### `PATCH /tickets/{ticket_id}`

Changes a ticket's status. The request body must contain a `status` string.

Allowed transitions:

| Current status | Allowed next statuses |
| --- | --- |
| `waiting` | `called`, `left` |
| `called` | `served`, `no-show`, `waiting` |

Calling a waiting ticket through this endpoint only succeeds if it is the next ticket and the service is not already processing a ticket. Other transitions return `409 Conflict`. Missing or unknown statuses return `422 Unprocessable Entity`.

**Example request**

```http
PATCH /api/v1/tickets/57
Content-Type: application/json
```

```json
{
  "status": "no-show"
}
```

**Example response — `200 OK`**

```json
{
  "id": 57,
  "status": "no-show",
  "service_id": 2,
  "service": "To Ship",
  "position": null,
  "in_line": null,
  "created_at": "2026-12-01T14:15:02+00:00",
  "called_at": null,
  "items": [
    {
      "item_name": "Pallets",
      "quantity": 2
    }
  ]
}
```

**Example error — `409 Conflict`**

```json
{
  "title": "Cannot go from no-show to served.",
  "status": 409
}
```

An unknown ticket ID returns `404 Not Found`:

```json
{
  "title": "Not Found",
  "status": 404
}
```

### `DELETE /tickets/{ticket_id}`

Deletes a ticket and its item rows.

**Example response — `204 No Content`**

The response body is empty. Deleting the same ID again returns `404 Not Found`:

```json
{
  "title": "Not Found",
  "status": 404
}
```

## Call next

### `POST /services/{service_id}/call-next`

Atomically calls the oldest waiting ticket for this service. There is no request body.

**Example request:** `POST /api/v1/services/2/call-next`

**Example response — `200 OK`**

```json
{
  "id": 57,
  "status": "called",
  "service_id": 2,
  "service": "To Ship",
  "position": null,
  "in_line": null,
  "created_at": "2026-12-01T14:15:02+00:00",
  "called_at": "2026-12-01T14:16:02+00:00",
  "items": [
    {
      "item_name": "Pallets",
      "quantity": 2
    }
  ]
}
```

If the service has no waiting ticket or is already processing a ticket, the endpoint returns `409 Conflict`. An unknown service returns `404 Not Found`.

**Example error — `409 Conflict`**

```json
{
  "title": "No one is waiting for this service.",
  "status": 409
}
```

**Example error — `404 Not Found`**

```json
{
  "title": "Not Found",
  "status": 404
}
```

## Reports

### `GET /reports/no-shows?day=YYYY-MM-DD`

Counts tickets whose `no_show_at` falls on the supplied Manila calendar day. Every service is returned, including services with a count of zero.

**Example request:** `GET /api/v1/reports/no-shows?day=2026-12-01`

**Example response — `200 OK`**

```json
{
  "day": "2026-12-01",
  "items": [
    {
      "service_id": 1,
      "service": "To Check",
      "no_show_count": 1
    },
    {
      "service_id": 2,
      "service": "To Ship",
      "no_show_count": 0
    }
  ]
}
```

The `day` parameter is required and must use `YYYY-MM-DD`; otherwise the endpoint returns `400 Bad Request`:

```json
{
  "title": "Invalid report day.",
  "status": 400,
  "errors": {
    "day": "Required date in YYYY-MM-DD format."
  }
}
```

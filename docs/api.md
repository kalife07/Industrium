# API design

Phase 2 of [PLAN.md](../PLAN.md). It replaces section 4 of the plan. The tables behind it are in [database.md](database.md).

**Status:** approved on 27 December 2026.

## 1. Changes from the plan

**New endpoints**

| Endpoint | Why |
|---|---|
| `POST /payments/preview` | Shows which months a payment covers, and the conversion, before it is saved. Only the API may calculate money |
| `POST /payments/:id/allocations` | Uses a tenant's leftover credit on later rent. Without it the credit could never be spent |
| `DELETE /tenants/:id/portal-access` | Unlinks a login, for example when an invitation link was forwarded to the wrong person |
| `GET /buildings` | Suggests existing building names, so "Cedar" and "Ceder" don't become two buildings |
| `POST /portal/tickets/:id/photos/:photoId/complete` | Tenants can't use the landlord endpoint that finishes an upload |

**Changed behaviour**

| Change | Why |
|---|---|
| Activating a lease accepts `chargesFrom` | A lease that started last year would otherwise appear with a year of false overdue rent |
| An active lease can be cancelled at any time, as long as it has no valid payment | A lease activated with the wrong rent could not be corrected: terminating it still blocks the same dates. `database.md` section 7 was updated to match |
| A payment pays the chosen lease's charges by default, not all of the tenant's | A tenant with two units pays for one of them |
| Ending or terminating a lease inside the protected period needs an explicit confirmation | The landlord may be about to do something illegal |
| A rate more than 20% away from the organization's own needs an explicit confirmation, also when setting that rate | Typing 8,950 instead of 89,500 would make a wrong receipt, and a wrong saved rate would hide the next mistakes. The 20% is my proposal |
| A resolved ticket can go back to `IN_PROGRESS` | The repair may not have worked |

None of this changes a table. The new flows were tried on the approved schema (section 14).

## 2. Conventions

- **Base path:** `/api/v1`. The interactive documentation is at `/api/docs`.
- **JSON** uses `camelCase`. Unknown fields are refused, including `organizationId`, which always comes from the signed-in user.
- **Money and rates are strings:** `"500.00"`, `"89500.0000"`. A currency always comes with an amount: `USD` or `LBP`.
- **Dates** are `YYYY-MM-DD`. **Timestamps** are UTC, `2026-12-27T16:30:00Z`. "Today" means today in Beirut.
- **IDs** are UUIDs. **Phone numbers** are E.164.
- **`PATCH`** changes only the fields sent. `null` clears an optional field.
- **Success codes:** 200, 201 when something is created, 202 when work continues in the background, 204 when there is nothing to return. Creating or changing a record returns the full record.
- Every response has an `X-Request-ID` header, which is also stored in the audit log.

**Lists** take `page` (from 1) and `pageSize` (default 20, maximum 100):

```json
{ "data": [], "meta": { "page": 1, "pageSize": 20, "total": 0 } }
```

**Errors** always have the same shape. The web app translates `code`; `message` is English, for developers.

```json
{
  "code": "VALIDATION_ERROR",
  "message": "Some fields are invalid.",
  "details": { "fields": [{ "field": "rentAmount", "code": "MUST_BE_POSITIVE" }] }
}
```

## 3. Sign-in and roles

The web app signs the user in with Supabase Auth and sends the access token as `Authorization: Bearer <token>`. For each request, the API:

1. verifies the token against Supabase's public keys;
2. reads the role, organization and status from `app.users`;
3. checks that the endpoint allows the role;
4. sets the database context, so row-level security applies.

**Landlord sign-up**

1. The user signs up with email and password in Supabase Auth and confirms the email. Supabase must be set to refuse sign-in before that.
2. The first request returns `ACCOUNT_SETUP_REQUIRED`, so the web app shows the organization form.
3. `POST /organizations` creates the organization and makes the user its landlord.

**Tenant sign-up**

1. The landlord creates an invitation and sends the link, by WhatsApp for example.
2. The tenant opens it and signs up or signs in. If they had to confirm their email, they open the link again.
3. `POST /invitations/accept` links the login to the tenant's profile.

**Situation of the account**

| Situation | Result |
|---|---|
| Missing, invalid or expired token | 401 `NOT_AUTHENTICATED` |
| Signed in, but no account in the app yet | 403 `ACCOUNT_SETUP_REQUIRED`, except on `POST /organizations` and `POST /invitations/accept` |
| User suspended | 403 `ACCOUNT_SUSPENDED` |
| Organization suspended, landlord | 403 `ORGANIZATION_SUSPENDED` on everything except `GET /me` |
| Organization suspended, tenant | Can still read leases and receipts; opening tickets, comments and photos return 403 `ORGANIZATION_SUSPENDED` |
| Wrong role for the endpoint | 403 `ROLE_NOT_ALLOWED` |
| Record doesn't exist, or belongs to someone else | 404 `NOT_FOUND` |

These errors, and `VALIDATION_ERROR`, can come from any endpoint and are not repeated below.

**Reading the tables below:** in field tables, "Create" and "Change" show what can be sent. "Required" and "optional" speak for themselves; "—" means the field can only be read.

## 4. Account and organization

| Endpoint | Role | Does | Errors |
|---|---|---|---|
| `GET /me` | Any | Returns the user and their organization | |
| `PATCH /me` | Any | Changes `fullName`, `phone`, `locale` | |
| `POST /organizations` | Signed in, no account yet | Creates the organization and its landlord. 201 | `ACCOUNT_ALREADY_EXISTS` |
| `GET /organizations/current` | Landlord | Returns the organization | |
| `PATCH /organizations/current` | Landlord | Changes it | |
| `POST /invitations/accept` | Signed in, tenant or no account yet | Body: `token`, `locale`. Links the login to the tenant profile | `INVITATION_INVALID`, `ACCOUNT_NOT_A_TENANT`, `ALREADY_LINKED_IN_ORGANIZATION` |

**`GET /me`** returns `id`, `role`, `fullName`, `email`, `phone`, `locale`, and `organization` with `id`, `name` and `status`. `organization` is `null` for tenants and admins.

**`POST /organizations`** takes `name` (required), `fullName` (required), `phone` and `locale` (required). The email comes from the token.

**Organization**

| Field | Change | Notes |
|---|---|---|
| `id`, `status`, `createdAt`, `updatedAt` | — | |
| `name` | optional | |
| `nameAr`, `phone`, `address` | optional | Printed on receipts and contracts |
| `defaultLocale` | optional | `ar`, `fr` or `en`. Also the default receipt language |
| `aiReadingEnabled` | optional | The screen must first explain that documents are sent to Anthropic. The change is logged |
| `aiMonthlyReadingLimit` | — | |
| `aiReadingsThisMonth` | — | Calendar month in Beirut |

## 5. Properties and buildings

All for landlords.

| Endpoint | Does | Errors |
|---|---|---|
| `GET /properties` | Filters: `status`, `type`, `caza`, `city`, `building`, `q` (reference, building, city, owner). By the number `reference` starts with, highest first. The rest follow, newest first, or by `reference` when `building` is given | |
| `GET /property-groups` | The same properties and filters, with the units of a building shown as one entry. By the number the building's name or the single unit's `reference` starts with, highest first. The rest follow, newest first | |
| `POST /properties` | Creates a property | `REFERENCE_ALREADY_USED` |
| `GET /properties/:id` | | |
| `PATCH /properties/:id` | | `REFERENCE_ALREADY_USED`, `PROPERTY_HAS_ACTIVE_LEASE` |
| `DELETE /properties/:id` | Only if nothing refers to it. Unfinished and rejected uploads don't count and are removed with it. 204 | `PROPERTY_IN_USE` |
| `GET /buildings` | A plain list of the building names already used, A to Z, at most 200. Filter: `q` | |

| Field | Create | Change | Notes |
|---|---|---|---|
| `id`, `createdAt`, `updatedAt` | — | — | |
| `type`, `caza`, `city` | required | optional | |
| `status` | optional | optional | Only `VACANT` or `UNDER_RENOVATION` can be sent. `RENTED` comes from the lease |
| `reference`, `neighborhood`, `building`, `floor`, `areaM2`, `notes` | optional | optional | `areaM2` is a string |
| `parkingSpaces`, `hasStorage` | optional | optional | Default 0 and false |
| `ownerName`, `ownerNameAr`, `ownerPhone` | optional | optional | Empty means the organization is the lessor |
| `cadastralZone`, `parcelNumber`, `sectionNumber` | optional | optional | From the title deed |
| `currentLease` | — | — | `id`, `tenantId`, `tenantName`, `endDate`, or `null` |

Each entry of `GET /property-groups` has `building` or `property`; the other is `null`.

- `building` is `name`, `caza`, `city`, `units`, `rented`, `vacant` and `underRenovation`. Its units come from `GET /properties` with the same `building`, `caza` and `city`.
- Units belong together when building name, caza and city are all the same. A building is still a text field, so a name spelled differently is a separate entry.
- Only units that match the filters are counted. A building with one matching unit is returned as that `property`.

**Utilities:** what each place costs now. Every property gets an entry when it is created, and loses it when it is deleted.

| Endpoint | Does | Errors |
|---|---|---|
| `GET /utilities` | Filter: `q` (name, reference, building, city). By the number the name or `reference` starts with, highest first. The rest follow, newest first | |
| `POST /utilities` | Adds a place that isn't one of the properties. Body: `name`. It appears nowhere else | |
| `GET /utilities/:id` | | |
| `PATCH /utilities/:id` | What isn't sent stays as it is | `UTILITY_OF_A_PROPERTY` when `name` is sent for a property |
| `DELETE /utilities/:id` | Only one added by hand. 204 | `UTILITY_OF_A_PROPERTY` |

| Field | Create | Change | Notes |
|---|---|---|---|
| `id`, `createdAt`, `updatedAt` | — | — | |
| `property` | — | — | `id`, `type`, `reference`, `building`, `floor`, `neighborhood`, `city`, `caza`, or `null` for a place added by hand |
| `name` | required | optional | `null` for a property |
| `water`, `electricity`, `tax`, `maintenance` | — | optional | Each is `{amount, currency}`, or `null` when there is no such bill. A new amount replaces the old one. Field code: `LBP_WITH_DECIMALS` |

## 6. Tenants

All for landlords.

| Endpoint | Does | Errors |
|---|---|---|
| `GET /tenants` | Filters: `q` (name, phone), `archived`. A to Z. Archived tenants are left out; `archived=true` lists only them | |
| `POST /tenants` | Creates a profile | |
| `GET /tenants/:id` | Adds `hasLeases` and `balances` | |
| `PATCH /tenants/:id` | | |
| `DELETE /tenants/:id` | Deletes a tenant who never had a lease, with the copies of their ID and any invitation. 204 | `TENANT_IN_USE` |
| `POST /tenants/:id/archive` | Hides the tenant from the list. Their leases and receipts are kept | `TENANT_HAS_ACTIVE_LEASE` |
| `POST /tenants/:id/restore` | Shows the tenant in the list again | |
| `POST /tenants/:id/invitation` | Returns `url` and `expiresAt`. The link is shown once, lasts 7 days and replaces any earlier one. 201 | `TENANT_ALREADY_LINKED` |
| `DELETE /tenants/:id/invitation` | Revokes the open invitation. 204 | `NOT_FOUND` if there is none |
| `DELETE /tenants/:id/portal-access` | Unlinks the login. The tenant can be invited again. 204 | `TENANT_NOT_LINKED` |

| Field | Create | Change | Notes |
|---|---|---|---|
| `id`, `createdAt`, `updatedAt` | — | — | |
| `fullName`, `phone` | required | optional | |
| `fullNameAr`, `email`, `nationality` | optional | optional | |
| `idDocumentType`, `idDocumentNumber` | optional | optional | Sent together. In lists the number is masked: `"•••1234"` |
| `emergencyContactName`, `emergencyContactPhone` | optional | optional | |
| `archivedAt` | — | — | `null` unless archived |
| `currentLeases` | — | — | Active leases that have started: `id`, `endDate` and `property` (`id`, `type`, `reference`, `building`, `city`) |
| `hasLeases` | — | — | Only for one tenant, not in lists |
| `portalStatus` | — | — | `NONE`, `INVITED` or `ACTIVE` |
| `balances` | — | — | Only for one tenant, not in lists. Per currency: `outstanding` (due up to today), `overdue` (due before today), `credit` |

- Any lease counts as "had a lease", drafts and cancelled ones included. Archiving is refused only while a lease is `ACTIVE`, even one that starts later.
- Archiving or restoring twice changes nothing.
- The audit log says that an ID number changed, never the number itself.
- The three endpoints for the portal, and `portalStatus`, are built in phase 5g.

The invitation secret is placed after a `#` in the link, so it never reaches server logs.

## 7. Leases

All for landlords.

| Endpoint | Does | Errors |
|---|---|---|
| `GET /leases` | Filters: `status`, `propertyId`, `tenantId`, `endsBefore`. Latest start first | |
| `POST /leases` | Saves a draft. Accepts `readingId` (section 11) from phase 5h | `TENANT_ARCHIVED`, `OLD_RENT_NOT_SUPPORTED`, `FINAL_PERIOD_AMOUNT_REQUIRED`, `FINAL_PERIOD_AMOUNT_NOT_ALLOWED`, `READING_NOT_OPEN` |
| `GET /leases/:id` | | |
| `PATCH /leases/:id` | Drafts only, except when `notes` is the only field sent | `LEASE_NOT_DRAFT`, and those of `POST` |
| `GET /leases/:id/schedule-preview` | The charges that activation would create. Optional: `chargesFrom` | `LEASE_NOT_DRAFT` |
| `POST /leases/:id/activate` | Creates the charges | `LEASE_NOT_DRAFT`, `TENANT_ARCHIVED`, `LEASE_SIGNATURE_DATE_REQUIRED`, `LEASE_DATES_OVERLAP`, `PROPERTY_STILL_OCCUPIED` |
| `POST /leases/:id/renew` | Creates a new draft lease. 201 | `LEASE_NOT_RENEWABLE`, `LEASE_ALREADY_RENEWED`, and those of `POST` |
| `POST /leases/:id/change-rent` | Another rent for later periods of an active lease, once the tenant agreed | `LEASE_NOT_ACTIVE`, `RENT_ALREADY_PAID` |
| `POST /leases/:id/end` | At or after the agreed end | `LEASE_NOT_ACTIVE`, `LEASE_NOT_YET_ENDED`, `PROTECTED_PERIOD_CONFIRMATION_REQUIRED` |
| `POST /leases/:id/terminate` | Before the agreed end | `LEASE_NOT_ACTIVE`, `LEASE_PAST_END`, `LEASE_ALREADY_RENEWED`, `PROTECTED_PERIOD_CONFIRMATION_REQUIRED` |
| `POST /leases/:id/cancel` | For a lease entered by mistake, or one that never took effect | `LEASE_NOT_CANCELLABLE`, `LEASE_ALREADY_RENEWED`, `LEASE_HAS_PAYMENTS` |
| `POST /leases/:id/contract` | Creates the bilingual PDF. 201 with the document | `LEASE_NOT_DRAFT`, `PDF_UNAVAILABLE` |
| `GET /leases/:id/rent-charges` | In order, including voided ones, except those that a rent change replaced | |

| Field | Create | Change (draft) | Notes |
|---|---|---|---|
| `id`, `status`, `previousLeaseId`, `renewalLeaseId`, `createdAt`, `updatedAt` | — | — | |
| `propertyId`, `tenantId` | required | optional | Responses add short `property` and `tenant` objects |
| `startDate`, `endDate` | required | optional | Last day included |
| `signedOn` | optional | optional | Required to activate |
| `isSeasonal` | required | optional | The landlord must choose |
| `rentAmount`, `currency`, `paymentFrequency` | required | optional | `rentAmount` is **per payment period** |
| `customRents` | optional | optional | Another rent for some periods: a list of `startDate`, `endDate` and `amount`, also **per payment period**. Sending it replaces the whole list |
| `rentChanges` | — | — | What `change-rent` recorded, in order: `startDate`, `endDate`, `untilEnd`, `amount`, `agreedOn`, `note` |
| `currentRentAmount` | — | — | The rent of today's period, or of the nearest one |
| `nextPeriodStart` | — | — | The first day a rent change can start on. `null` when there is none |
| `yearlyRent` | — | — | `rentAmount` × periods per year. `null` when some periods have another rent |
| `finalPeriodAmount` | depends | depends | Required when the last period is shorter, refused otherwise |
| `protectedEndDate` | — | — | Calculated. `null` for seasonal leases |
| `terminatedOn` | — | — | |
| `templateVersion`, `languagePair`, `prevailingLanguage` | — | — | Set by `/contract`. Cleared if the draft is edited, so an outdated contract isn't used. Changing only `signedOn` or `notes` clears nothing: the contract leaves that date blank to fill in by hand, and never shows the notes |
| `notes` | optional | optional | Private to the landlord. Can be changed at any time, on its own |
| `contractDocumentId` | — | — | The current contract, or `null` |
| `hasPayments` | — | — | Whether a valid payment was recorded for this lease or pays its rent. It can't be cancelled then |
| `warnings` | — | — | See below |

**Actions**

| Action | Body | Details |
|---|---|---|
| `activate` | `signedOn`, `chargesFrom` | Only periods starting on or after `chargesFrom` get a charge; earlier ones count as settled outside the app. Left out, all periods get one |
| `renew` | `endDate`, `rentAmount` required; `startDate`, `signedOn`, `currency`, `paymentFrequency`, `finalPeriodAmount`, `notes` optional | Starts the day after the old lease ends unless `startDate` says later. Other values are copied, except `customRents`, which belong to the old dates. Only `ACTIVE` and `ENDED` leases |
| `change-rent` | `startDate`, `amount`, `agreedOn` required; `endDate`, `note` | From the first day of a payment period that hasn't started to the last day of one, or to the end of the lease. All those periods must be unpaid. Their charges are voided and replaced |
| `end` | `confirmProtectedPeriod` | |
| `terminate` | `terminatedOn`, `reason` required; `confirmProtectedPeriod` | `terminatedOn` can't be in the future. Charges for later periods are voided, and anything paid on them becomes credit |
| `cancel` | `reason` required | A draft, or an active lease without a valid payment. All its charges are voided. If this renewal had ended the previous lease, that lease is active again |
| `contract` | `languagePair`, `prevailingLanguage` required | Marked as a draft template until a lawyer approves the wording |

- `PROPERTY_STILL_OCCUPIED` means an earlier lease on the property is past its end but nobody has closed it. `details` has its `leaseId`.
- `LEASE_ALREADY_RENEWED` on `terminate` and `cancel` means the renewal is already active, so it has to be cancelled first. `details` has its `leaseId`.
- `FINAL_PERIOD_AMOUNT_REQUIRED` gives the shorter period as `periodStart` and `periodEnd`.
- `TENANT_ARCHIVED` means the tenant has to be restored first.
- Dates can't be later than 31/12/2100, and LBP amounts can't have decimals.
- When a renewal is activated and has already started, the old lease becomes `ENDED` at once. Otherwise the daily job does it on the start date.
- `end` and `terminate` return `PROTECTED_PERIOD_CONFIRMATION_REQUIRED` with the protected end date until `confirmProtectedPeriod` is `true`.

**Different rents.** Each entry of `customRents` covers whole payment periods, from the first day of one to the last day of the same or a later one, so no amount is ever divided. A shorter last period keeps `finalPeriodAmount`. Problems are a `VALIDATION_ERROR` on `customRents`:

| Code | Means |
|---|---|
| `NOT_WHOLE_PERIODS` | The days don't match the payment periods, for example after the lease's dates changed. `details` has `part` (`startDate` or `endDate`) and `nearest`, the one or two closest days that would do |
| `BEFORE_START` | The last day comes before the first |
| `OVERLAP` | A period has two different rents |
| `LBP_WITH_DECIMALS` | |
| `ENTER_AGAIN` | The currency or the payment frequency changed without sending `customRents` again. The old numbers would mean something else |

**Rent changes.** The latest change counts for a period, then `customRents`, then `rentAmount`. A shorter last period keeps `finalPeriodAmount`. Problems with a field are a `VALIDATION_ERROR` on it: `ALREADY_STARTED`, `NOT_WHOLE_PERIODS`, `BEFORE_START`, `UNCHANGED`, `LBP_WITH_DECIMALS`, `IN_FUTURE` or `BEFORE_SIGNATURE`. `RENT_ALREADY_PAID` gives the `periodStart` of the first period that is paid, even in part, or was settled outside the app.

**Warnings** never block anything:

| Code | Shown when |
|---|---|
| `ENDS_INSIDE_PROTECTED_PERIOD` | The agreed end is before the protected end |
| `RENT_CHANGED_INSIDE_PROTECTED_PERIOD` | A renewal starts inside the protected period with another currency, or a rent that is higher at its peak or on average |
| `RENT_RISES_INSIDE_PROTECTED_PERIOD` | `customRents` or a rent change make a later period inside the protection cost more than the first one |
| `REGISTRATION_NEEDED` | The lease is longer than three years |
| `PAST_AGREED_END` | It is still active after its agreed end |

**Schedule preview:** `currency`, `total` and `charges`, each with `sequence`, `periodStart`, `periodEnd`, `dueDate` and `amount`.

**Rent charge:** `id`, `leaseId`, `sequence`, `periodStart`, `periodEnd`, `dueDate`, `amount`, `currency`, `paidAmount`, `outstandingAmount`, `paymentStatus` (`UNPAID`, `PARTIAL`, `PAID`), `isOverdue`, `voidedAt`, `voidReason`. The four calculated fields are `null` on a voided charge.

## 8. Payments

All for landlords.

| Endpoint | Does | Errors |
|---|---|---|
| `GET /payments` | Filters: `tenantId`, `leaseId` (recorded for this lease, or used for its rent), `currency`, `method`, `receivedFrom`, `receivedTo`, `voided`. Latest receipt first | |
| `POST /payments/preview` | Same body as `POST /payments`. Returns `allocations`, each also with `stillOwed`, and `creditAmount`. Saves nothing | Those of `POST /payments` |
| `POST /payments` | Records the payment and its receipt. 201 | See below |
| `GET /payments/:id` | | |
| `POST /payments/:id/allocations` | Uses the remaining credit. Body: `leaseId` or `rentChargeIds`, `exchangeRate` only if a conversion is needed and the payment has no rate, and `confirmRate` | `PAYMENT_VOIDED`, `NO_CREDIT_LEFT`, `LEASE_NOT_PAYABLE`, `CHARGE_NOT_PAYABLE`, `EXCHANGE_RATE_REQUIRED`, `RATE_CONFIRMATION_REQUIRED` |
| `POST /payments/:id/void` | Body: `reason`. The receipt number stays used | `PAYMENT_VOIDED` |
| `GET /payments/:id/receipt` | Returns `url` and `expiresAt` for the PDF | `PDF_UNAVAILABLE` |

| Field | Create | Notes |
|---|---|---|
| `id`, `receiptNumber`, `createdAt`, `updatedAt` | — | |
| `leaseId` | required | Must be a lease that was activated |
| `tenantId` | — | From the lease. Responses add short `tenant` and `lease` objects |
| `amount`, `currency`, `method` | required | LBP must be a whole number |
| `receivedOn` | required | Not in the future |
| `exchangeRate` | depends | Required for LBP, or when a charge is in another currency |
| `confirmRate` | optional | `true` to accept a rate more than 20% away from the one set for `receivedOn`, or from today's if there was none. Without any rate set, nothing is compared |
| `reference` | optional | |
| `rentChargeIds` | optional | Charges to pay, in this order. They may belong to the tenant's other leases |
| `receiptLocale` | optional | Language of the receipt. Default: the organization's |
| `allocations` | — | `rentChargeId`, `leaseId`, `periodStart`, `periodEnd`, `amountInChargeCurrency`, `chargeCurrency`, `amountInPaymentCurrency`, `exchangeRate` |
| `creditAmount` | — | What is left, in the payment's currency. `null` when the payment is voided |
| `voidedAt`, `voidReason` | — | |

**Errors when recording a payment:** `IDEMPOTENCY_KEY_REQUIRED`, `IDEMPOTENCY_KEY_REUSED`, `LEASE_NOT_PAYABLE`, `CHARGE_NOT_PAYABLE`, `EXCHANGE_RATE_REQUIRED`, `RATE_CONFIRMATION_REQUIRED`. `CHARGE_NOT_PAYABLE` gives the `rentChargeId`, `IDEMPOTENCY_KEY_REUSED` the `paymentId`, and `RATE_CONFIRMATION_REQUIRED` the `currentRate`. Field codes: `LBP_WITH_DECIMALS`, `IN_FUTURE`, and `ALREADY_SET` for a rate sent with credit that already has one.

- **Which charges are paid:** without `rentChargeIds`, the lease's unpaid charges, oldest first, including future ones. What remains after that is credit.
- **`Idempotency-Key`** is a UUID made when the form opens. The same key with the same payment returns the first one with 200. The same key with different details is refused with `IDEMPOTENCY_KEY_REUSED`.
- **A payment can't be edited.** To correct one, void it and record it again.
- **The receipt PDF** is made right after the answer is sent. If that fails, the payment stands and the PDF is made on the next request. It is printed only from what was saved with the payment, so a reprint says the same after a name or a rate changes. A voided payment gets a second PDF, stamped as cancelled. Credit used later doesn't change the receipt.

**Example**

```http
POST /api/v1/payments
Idempotency-Key: <a new UUID>

{
  "leaseId": "…", "amount": "50000000", "currency": "LBP", "method": "CASH",
  "receivedOn": "2026-12-27", "exchangeRate": "89500"
}
```

```json
{
  "id": "…", "receiptNumber": 42,
  "amount": "50000000.00", "currency": "LBP", "exchangeRate": "89500.0000",
  "allocations": [
    { "rentChargeId": "…", "periodStart": "2026-12-01", "periodEnd": "2026-12-31",
      "amountInChargeCurrency": "500.00", "chargeCurrency": "USD",
      "amountInPaymentCurrency": "44750000.00", "exchangeRate": "89500.0000" },
    { "rentChargeId": "…", "periodStart": "2027-01-01", "periodEnd": "2027-01-31",
      "amountInChargeCurrency": "58.66", "chargeCurrency": "USD",
      "amountInPaymentCurrency": "5250000.00", "exchangeRate": "89500.0000" }
  ],
  "creditAmount": "0.00"
}
```

The example leaves out some fields.

## 9. Expenses and exchange rates

All for landlords.

| Endpoint | Does | Errors |
|---|---|---|
| `GET /expenses` | Filters: `propertyId`, `building`, `category`, `borneBy`, `incurredFrom`, `incurredTo`, `voided`. Latest first | |
| `POST /expenses` | Accepts `readingId` (section 11) | `BUILDING_NOT_FOUND`, `EXCHANGE_RATE_REQUIRED`, `RATE_CONFIRMATION_REQUIRED`, `READING_NOT_OPEN` |
| `GET /expenses/:id` | | |
| `PATCH /expenses/:id` | | `EXPENSE_VOIDED`, and those of `POST` |
| `POST /expenses/:id/void` | Body: `reason` | `EXPENSE_VOIDED` |
| `GET /exchange-rates` | Latest first | |
| `POST /exchange-rates` | Body: `rate` (required), `effectiveDate` (default today, and may be in the future), `confirmRate` as for payments. A correction is a new rate | `RATE_CONFIRMATION_REQUIRED` |
| `GET /exchange-rates/current` | The rate that applies today, or on the date in `on` | `EXCHANGE_RATE_NOT_SET` |

| Expense field | Create | Change | Notes |
|---|---|---|---|
| `id`, `voidedAt`, `voidReason`, `createdAt`, `updatedAt` | — | — | |
| `propertyId` or `building` | one required | optional | `building` must be the building of one of the properties |
| `category`, `borneBy`, `amount`, `currency`, `incurredOn` | required | optional | `borneBy` is recorded only; nothing is billed |
| `exchangeRate` | depends | optional | Required for LBP |
| `confirmRate` | optional | optional | As for payments |
| `vendor`, `description` | optional | optional | |

**Exchange rate:** `id`, `rate`, `effectiveDate`, `setByUserId`, `createdAt`.

## 10. Tickets

| Endpoint | Does | Errors |
|---|---|---|
| `GET /tickets` | Filters: `status`, `category`, `propertyId`, `tenantId`. Newest first | |
| `POST /tickets` | Body: `propertyId`, `category`, `title` required; `leaseId`, `description` optional | `LEASE_PROPERTY_MISMATCH` |
| `GET /tickets/:id` | Adds `photos` | |
| `PATCH /tickets/:id/status` | Body: `status` | `TICKET_STATUS_NOT_ALLOWED` |
| `GET /tickets/:id/comments` | Oldest first | |
| `POST /tickets/:id/comments` | Body: `body` | `TICKET_CLOSED` |

These are for landlords. Tenants have their own versions in section 13.

- **Allowed steps:** `OPEN` → `IN_PROGRESS` → `RESOLVED` → `CLOSED`, and `RESOLVED` → `IN_PROGRESS`.
- With a `leaseId`, that lease's tenant sees the ticket. Without one, only the landlord does.
- **Ticket:** `id`, `propertyId`, `leaseId`, `tenantId`, short `property` and `tenant` objects, `category`, `title`, `description`, `status`, `openedByRole`, `resolvedAt`, `closedAt`, `createdAt`, `updatedAt`.
- **Comment:** `id`, `authorRole`, `authorName`, `body`, `createdAt`. Tenants see the organization's name instead of the landlord's.

## 11. Documents and AI reading

All for landlords.

| Endpoint | Does | Errors |
|---|---|---|
| `POST /documents/upload-url` | Registers the file and returns `documentId`, `uploadUrl`, `expiresAt`. 201 | `DOCUMENT_TYPE_NOT_UPLOADABLE`, `DOCUMENT_PARENT_INVALID`, `FILE_TYPE_NOT_ALLOWED`, `FILE_TOO_LARGE`, `TOO_MANY_PHOTOS` |
| `POST /documents/:id/complete` | Checks the uploaded file and releases it | `FILE_MISSING`, `FILE_REJECTED`, `DOCUMENT_NOT_PENDING` |
| `GET /documents` | Only checked files. One of `propertyId`, `tenantId`, `leaseId`, `paymentId`, `expenseId`, `ticketId` is required, or `unlinked=true`. Filter: `type` | |
| `GET /documents/:id/download-url` | Returns `url` and `expiresAt` | `DOCUMENT_NOT_AVAILABLE` |
| `DELETE /documents/:id` | Deletes the record and the file. 204 | `DOCUMENT_NOT_DELETABLE` |
| `POST /document-readings` | Body: `documentId`. Starts reading. 202 | `AI_READING_DISABLED`, `AI_LIMIT_REACHED`, `DOCUMENT_NOT_READABLE`, `DOCUMENT_NOT_AVAILABLE`, `READING_ALREADY_RUNNING` |
| `GET /document-readings/:id` | The web app asks every 2 seconds until it is no longer `PROCESSING` | |
| `POST /document-readings/:id/discard` | Erases the values that were read | `READING_NOT_OPEN` |

**Uploading a file**

1. `upload-url` takes `type`, `fileName`, `mimeType`, `sizeBytes`, and the ID of the record the file belongs to. `INVOICE` and `SIGNED_LEASE` can be sent without one, so that AI can read them first.
2. The browser sends the file straight to storage. The upload link lasts 2 hours, a limit set by Supabase.
3. `complete` checks the real file type and size and removes location data and other hidden notes. A bad file is deleted, and `FILE_REJECTED` says why in `details.reason`: `WRONG_TYPE`, `TOO_LARGE`, `DAMAGED` or `TOO_MANY_PIXELS` (more than 64 megapixels).

The API writes the checked copy to a new place. Using the upload link again can't change it.

**Rules**

- PDF, JPEG, PNG and WebP, up to 20 MB. Property and ticket photos can't be PDF. A property's map (`PROPERTY_MAP`) can only be JPEG or PNG. There are at most 10 photos per ticket. The 10 is my proposal.
- Generated contracts and receipts can't be uploaded or deleted.
- Property and ticket photos are stored as JPEG, at most 2048 pixels on the longer side, so pages open quickly on a phone. Maps are too, but at most 4096 pixels, so small text stays readable. Scans keep their size and quality.
- Download links last 5 minutes. The `url` of a photo or map lasts an hour, because a page with pictures stays open longer. Asking for an ID card or passport is logged each time.

**Document:** `id`, `type`, `status`, `fileName`, `mimeType`, `sizeBytes`, the six parent IDs, `url` and `createdAt`. `url` is filled in only for maps and for property and ticket photos, so lists can show them directly.

**Reading:** `id`, `documentId`, `kind`, `status`, `fields`, `issues`, `failureCode`.

| Kind | `fields`, each of which may be `null` |
|---|---|
| `EXPENSE_BILL` | `category`, `amount`, `currency`, `incurredOn`, `vendor`, `description` |
| `SIGNED_LEASE` | `tenantFullName`, `tenantFullNameAr`, `propertyDescription`, `signedOn`, `startDate`, `endDate`, `rentAmount`, `currency`, `paymentFrequency` |

- `issues` lists the fields to highlight: `field` and `code` (`MISSING`, `INVALID`, `DOUBTFUL`).
- `failureCode` is `TIMEOUT`, `REFUSED`, `TOO_MANY_PAGES`, `UNREADABLE` or `PROVIDER_ERROR`. The form then opens empty.
- The landlord always chooses the property, the tenant, who bears a cost, and whether a lease is seasonal. AI never fills those in.
- Sending `readingId` to `POST /expenses` or `POST /leases` attaches the document, confirms the reading and erases the values that were read.

## 12. Dashboard

All for landlords.

**`GET /dashboard/summary`** takes `from` and `to` (default: the current month).

| Field | Contains |
|---|---|
| `exchangeRate` | Today's `rate` and its `effectiveDate`, or `null` |
| `occupancy` | `rented`, `vacant`, `underRenovation`, and `rate` (`"0.87"`, or `null` when there is nothing to rent) |
| `fromDate`, `toDate` | The period used |
| `rent` | For each currency: `expected`, `collected`, `outstanding`, `overdue` |
| `combinedUsd` | `collected`, `outstanding`, `overdue`. The last two are `null` if they need a rate and none is set |
| `leases` | `endingWithin90Days`, `pastEnd` |
| `tickets` | `open`, `inProgress` |

- `expected` and `collected` cover the charges due in the period. `outstanding` and `overdue` are always as of today.
- In `combinedUsd`, money received in USD counts as it is. Money received in LBP is converted at the rate saved on its payment. LBP still owed is converted at today's rate.

**`GET /dashboard/income-by-month`** takes `from` and `to` (months, `2026-01`, at most 24) and `currency`. `currency` is required; without `from` and `to` it covers the last 12 months. It returns `month`, `expected` and `collected` for each month.

**`GET /dashboard/alerts`** returns two lists of at most 50, each with its `total`:

- `overdue`: `tenant`, `lease`, `property`, `currency`, `overdueAmount`, `oldestDueDate`, `daysOverdue`. The oldest comes first.
- `endingLeases`: `lease`, `tenant`, `property`, `endDate`, `protectedEndDate`, `isPastEnd`, `isProtected`. The soonest comes first.

Both `leases` and `endingLeases` count only active leases, and leave out one whose renewal has been activated: the landlord has already decided. `isProtected` is true when the protected end is later than the agreed end and hasn't passed. `tenant` contains `id` and `fullName`, `lease` contains `id`, and `property` contains `id`, `type`, `reference`, `city`, `building` and `floor`.

## 13. Tenant portal, admin and health

**Portal**, for tenants. It returns only the tenant's own records, from every organization they rent from.

| Endpoint | Does | Errors |
|---|---|---|
| `GET /portal/leases` | Active, ended and terminated leases | |
| `GET /portal/leases/:id/contract` | Returns `url` and `expiresAt`. The signed copy if there is one, otherwise the generated one | `CONTRACT_NOT_AVAILABLE` |
| `GET /portal/rent-charges` | Filter: `leaseId`. Without voided charges | |
| `GET /portal/payments` | Filter: `leaseId`. Voided ones are marked | |
| `GET /portal/payments/:id/receipt` | Returns `url` and `expiresAt` | `RECEIPT_NOT_READY` |
| `GET /portal/tickets` | Filter: `status` | |
| `POST /portal/tickets` | Body: `leaseId`, `category`, `title` required; `description` optional | `LEASE_NOT_ACTIVE` |
| `GET /portal/tickets/:id` | Adds `photos` | |
| `GET /portal/tickets/:id/comments` | | |
| `POST /portal/tickets/:id/comments` | Body: `body` | `TICKET_CLOSED` |
| `POST /portal/tickets/:id/photos` | Body: `fileName`, `mimeType`, `sizeBytes`. Returns `photoId`, `uploadUrl`, `expiresAt`. 201 | `TICKET_CLOSED`, `FILE_TYPE_NOT_ALLOWED`, `FILE_TOO_LARGE`, `TOO_MANY_PHOTOS` |
| `POST /portal/tickets/:id/photos/:photoId/complete` | Checks and releases the photo | `FILE_MISSING`, `FILE_REJECTED`, `DOCUMENT_NOT_PENDING` |

Only these fields are returned:

| Record | Fields |
|---|---|
| Lease | `id`, `status`, `startDate`, `endDate`, `terminatedOn`, `isSeasonal`, `rentAmount`, `currency`, `paymentFrequency` |
| Its property | `type`, `caza`, `city`, `neighborhood`, `building`, `floor` |
| Its organization | `name`, `nameAr`, `phone` |
| Rent charge | As in section 7, without `voidedAt` and `voidReason` |
| Payment | `id`, `receiptNumber`, `leaseId`, `amount`, `currency`, `method`, `receivedOn`, `exchangeRate`, `allocations`, `creditAmount`, `voidedAt` |
| Ticket and comment | As in section 10 |

Tenants never receive private notes, the owner's details, title-deed details, expenses, or the landlord's warnings.

**Admin**

| Endpoint | Does | Errors |
|---|---|---|
| `GET /admin/organizations` | Filters: `status`, `q`. Returns `id`, `name`, `status`, `createdAt` | |
| `PATCH /admin/organizations/:id/status` | Body: `status`, `reason`. Logged | |

**Public:** `GET /health` returns 200 `{"status": "ok"}`, or 503 when the database can't be reached. It is the only endpoint without sign-in.

## 14. Error codes

| Status | Codes |
|---|---|
| 401 | `NOT_AUTHENTICATED` |
| 403 | `ACCOUNT_SETUP_REQUIRED`, `ACCOUNT_SUSPENDED`, `ORGANIZATION_SUSPENDED`, `ROLE_NOT_ALLOWED`, `ACCOUNT_NOT_A_TENANT`, `AI_READING_DISABLED` |
| 404 | `NOT_FOUND`, `CONTRACT_NOT_AVAILABLE`, `EXCHANGE_RATE_NOT_SET` |
| 409, state doesn't allow it | `ACCOUNT_ALREADY_EXISTS`, `ALREADY_LINKED_IN_ORGANIZATION`, `TENANT_ALREADY_LINKED`, `TENANT_NOT_LINKED`, `TENANT_IN_USE`, `TENANT_HAS_ACTIVE_LEASE`, `TENANT_ARCHIVED`, `REFERENCE_ALREADY_USED`, `PROPERTY_HAS_ACTIVE_LEASE`, `PROPERTY_IN_USE`, `PROPERTY_STILL_OCCUPIED`, `UTILITY_OF_A_PROPERTY`, `LEASE_NOT_DRAFT`, `LEASE_NOT_ACTIVE`, `LEASE_DATES_OVERLAP`, `LEASE_NOT_RENEWABLE`, `LEASE_ALREADY_RENEWED`, `LEASE_NOT_YET_ENDED`, `LEASE_PAST_END`, `LEASE_NOT_CANCELLABLE`, `LEASE_HAS_PAYMENTS`, `RENT_ALREADY_PAID`, `LEASE_NOT_PAYABLE`, `CHARGE_NOT_PAYABLE`, `NO_CREDIT_LEFT`, `PAYMENT_VOIDED`, `EXPENSE_VOIDED`, `IDEMPOTENCY_KEY_REUSED`, `TICKET_STATUS_NOT_ALLOWED`, `TICKET_CLOSED`, `DOCUMENT_NOT_PENDING`, `DOCUMENT_NOT_AVAILABLE`, `DOCUMENT_NOT_DELETABLE`, `READING_ALREADY_RUNNING`, `READING_NOT_OPEN`, `RECEIPT_NOT_READY` |
| 409, needs confirmation | `PROTECTED_PERIOD_CONFIRMATION_REQUIRED`, `RATE_CONFIRMATION_REQUIRED` |
| 422 | `VALIDATION_ERROR`, `INVITATION_INVALID`, `OLD_RENT_NOT_SUPPORTED`, `FINAL_PERIOD_AMOUNT_REQUIRED`, `FINAL_PERIOD_AMOUNT_NOT_ALLOWED`, `LEASE_SIGNATURE_DATE_REQUIRED`, `LEASE_PROPERTY_MISMATCH`, `BUILDING_NOT_FOUND`, `EXCHANGE_RATE_REQUIRED`, `IDEMPOTENCY_KEY_REQUIRED`, `DOCUMENT_TYPE_NOT_UPLOADABLE`, `DOCUMENT_PARENT_INVALID`, `DOCUMENT_NOT_READABLE`, `FILE_TYPE_NOT_ALLOWED`, `FILE_TOO_LARGE`, `FILE_MISSING`, `FILE_REJECTED`, `TOO_MANY_PHOTOS` |
| 429 | `AI_LIMIT_REACHED` |
| 405 | `METHOD_NOT_ALLOWED` |
| 500 | `INTERNAL_ERROR`, without details |
| 503 | `DATABASE_UNAVAILABLE`, only on `GET /health`. `AUTH_UNAVAILABLE`, when Supabase's public keys can't be read. `STORAGE_UNAVAILABLE`, when the stored files can't be reached. `PDF_UNAVAILABLE`, when a PDF can't be made |

**What was checked:** correcting a wrong lease, partial charges, redoing a renewal, spending credit on another lease and unlinking a login were run on Supabase's Postgres 17 image with the approved schema (20 checks, all passed). The API itself doesn't exist yet; its rules are tested as each part is built.

**Kept inside the API** and never returned: `next_receipt_number`, `receipt_snapshot`, `idempotency_key`, `token_hash`, `storage_path`, `sha256`, `model`, `prompt_version`, `input_tokens`, `output_tokens`, `changed_fields`, and the audit log.

## 15. Open question

The default applies until it is answered, at the latest in phase 5g.

| Question | Default |
|---|---|
| Should tenants see their three-year protected end date in the portal? | No, until a lawyer confirms how it applies to renewals, offices and shops. A wrong date could mislead them |

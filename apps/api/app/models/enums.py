"""Stored as text with a check constraint. tests/test_schema.py compares these with the database."""

from enum import StrEnum


class Role(StrEnum):
    ADMIN = "ADMIN"
    LANDLORD = "LANDLORD"
    TENANT = "TENANT"


class Locale(StrEnum):
    AR = "ar"
    FR = "fr"
    EN = "en"


class AccountStatus(StrEnum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"


class Currency(StrEnum):
    USD = "USD"
    LBP = "LBP"


class PropertyType(StrEnum):
    APARTMENT = "APARTMENT"
    CHALET = "CHALET"
    OFFICE = "OFFICE"
    RETAIL = "RETAIL"
    AGRICULTURE = "AGRICULTURE"
    INDUSTRIAL = "INDUSTRIAL"
    RECREATIONAL = "RECREATIONAL"
    SPORT = "SPORT"
    RESTAURANT = "RESTAURANT"
    SHOWROOM = "SHOWROOM"
    WAREHOUSE = "WAREHOUSE"
    CAR_DEALER = "CAR_DEALER"
    CAR_SERVICE = "CAR_SERVICE"
    DRIVING_SCHOOL = "DRIVING_SCHOOL"
    VACANT = "VACANT"
    NOT_FOR_RENT = "NOT_FOR_RENT"


class PropertyStatus(StrEnum):
    VACANT = "VACANT"
    RENTED = "RENTED"
    UNDER_RENOVATION = "UNDER_RENOVATION"


class Caza(StrEnum):
    BEIRUT = "BEIRUT"
    BAABDA = "BAABDA"
    ALEY = "ALEY"
    CHOUF = "CHOUF"
    METN = "METN"
    KESERWAN = "KESERWAN"
    JBEIL = "JBEIL"
    TRIPOLI = "TRIPOLI"
    ZGHARTA = "ZGHARTA"
    KOURA = "KOURA"
    BATROUN = "BATROUN"
    BSHARRI = "BSHARRI"
    MINIEH_DANNIEH = "MINIEH_DANNIEH"
    AKKAR = "AKKAR"
    ZAHLE = "ZAHLE"
    WEST_BEKAA = "WEST_BEKAA"
    RACHAYA = "RACHAYA"
    BAALBEK = "BAALBEK"
    HERMEL = "HERMEL"
    SIDON = "SIDON"
    TYRE = "TYRE"
    JEZZINE = "JEZZINE"
    NABATIEH = "NABATIEH"
    BINT_JBEIL = "BINT_JBEIL"
    MARJAYOUN = "MARJAYOUN"
    HASBAYA = "HASBAYA"


class IdDocumentType(StrEnum):
    ID_CARD = "ID_CARD"
    PASSPORT = "PASSPORT"


class LeaseStatus(StrEnum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    ENDED = "ENDED"
    TERMINATED = "TERMINATED"
    CANCELLED = "CANCELLED"


class PaymentFrequency(StrEnum):
    MONTHLY = "MONTHLY"
    QUARTERLY = "QUARTERLY"
    SEMI_ANNUAL = "SEMI_ANNUAL"
    ANNUAL = "ANNUAL"


class LanguagePair(StrEnum):
    AR_FR = "AR_FR"
    AR_EN = "AR_EN"


class PaymentMethod(StrEnum):
    CASH = "CASH"
    BANK_TRANSFER = "BANK_TRANSFER"
    MONEY_TRANSFER = "MONEY_TRANSFER"
    CHEQUE = "CHEQUE"


class ExpenseCategory(StrEnum):
    BUILDING_MAINTENANCE = "BUILDING_MAINTENANCE"
    GENERATOR = "GENERATOR"
    WATER = "WATER"
    MUNICIPAL_TAX = "MUNICIPAL_TAX"
    REPAIR = "REPAIR"
    OTHER = "OTHER"


class CostBearer(StrEnum):
    LANDLORD = "LANDLORD"
    TENANT = "TENANT"


class TicketCategory(StrEnum):
    PLUMBING = "PLUMBING"
    ELECTRICAL = "ELECTRICAL"
    ELEVATOR = "ELEVATOR"
    GENERATOR = "GENERATOR"
    OTHER = "OTHER"


class TicketStatus(StrEnum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"


class CommentAuthorRole(StrEnum):
    LANDLORD = "LANDLORD"
    TENANT = "TENANT"


class DocumentType(StrEnum):
    TITLE_DEED = "TITLE_DEED"
    PROPERTY_PHOTO = "PROPERTY_PHOTO"
    PROPERTY_MAP = "PROPERTY_MAP"
    ID_CARD = "ID_CARD"
    PASSPORT = "PASSPORT"
    LEASE_CONTRACT = "LEASE_CONTRACT"
    SIGNED_LEASE = "SIGNED_LEASE"
    RECEIPT = "RECEIPT"
    INVOICE = "INVOICE"
    TICKET_PHOTO = "TICKET_PHOTO"
    OTHER = "OTHER"


class DocumentStatus(StrEnum):
    PENDING = "PENDING"
    AVAILABLE = "AVAILABLE"
    REJECTED = "REJECTED"


class ReadingKind(StrEnum):
    EXPENSE_BILL = "EXPENSE_BILL"
    SIGNED_LEASE = "SIGNED_LEASE"


class ReadingStatus(StrEnum):
    PROCESSING = "PROCESSING"
    READY = "READY"
    CONFIRMED = "CONFIRMED"
    DISCARDED = "DISCARDED"
    FAILED = "FAILED"

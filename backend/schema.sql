CREATE DATABASE IF NOT EXISTS smart_parking
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE smart_parking;

CREATE TABLE IF NOT EXISTS cards (
  rfid_uid VARCHAR(64) PRIMARY KEY,
  card_type ENUM('member', 'guest') NOT NULL DEFAULT 'guest',
  label VARCHAR(100) NOT NULL,
  is_locked TINYINT(1) NOT NULL DEFAULT 0,
  in_use TINYINT(1) NOT NULL DEFAULT 0
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS members (
  student_id VARCHAR(32) PRIMARY KEY,
  full_name VARCHAR(120) NOT NULL,
  role ENUM('student', 'lecturer') NOT NULL DEFAULT 'student',
  rfid_uid VARCHAR(64) UNIQUE NOT NULL,
  registered_plate VARCHAR(32) NOT NULL,
  vehicle_type ENUM('oto', 'xe_tai') NOT NULL DEFAULT 'oto',
  balance BIGINT NOT NULL DEFAULT 0,
  password_hash VARCHAR(64) NOT NULL,
  is_locked TINYINT(1) NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_members_card FOREIGN KEY (rfid_uid) REFERENCES cards(rfid_uid) ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS parking_slots (
  slot_id INT PRIMARY KEY,
  status ENUM('empty', 'occupied', 'misaligned', 'error') NOT NULL DEFAULT 'empty',
  distance_cm FLOAT NULL,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS parking_sessions (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  rfid_uid VARCHAR(64) NOT NULL,
  slot_id INT NULL,
  card_type ENUM('member', 'guest') NOT NULL DEFAULT 'guest',
  vehicle_type ENUM('oto', 'xe_tai') NOT NULL DEFAULT 'oto',
  plate_in VARCHAR(32) NOT NULL,
  plate_out VARCHAR(32) NULL,
  time_in DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  time_out DATETIME NULL,
  fee BIGINT NOT NULL DEFAULT 0,
  payment_method ENUM('wallet', 'cash', 'none') NOT NULL DEFAULT 'none',
  status ENUM('parked', 'awaiting_cash', 'completed', 'alert_mismatch', 'entry_pending', 'entry_cancelled') NOT NULL DEFAULT 'parked',
  exit_token CHAR(36) NULL UNIQUE,
  entry_token CHAR(36) NULL UNIQUE,
  CONSTRAINT fk_sessions_card FOREIGN KEY (rfid_uid) REFERENCES cards(rfid_uid) ON UPDATE CASCADE,
  CONSTRAINT fk_sessions_slot FOREIGN KEY (slot_id) REFERENCES parking_slots(slot_id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS transactions (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  student_id VARCHAR(32) NULL,
  rfid_uid VARCHAR(64) NOT NULL,
  tx_type ENUM('topup', 'parking_fee_wallet', 'parking_fee_cash') NOT NULL,
  amount BIGINT NOT NULL,
  description VARCHAR(255) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  topup_request_id CHAR(36) NULL,
  topup_method ENUM('bank_transfer', 'momo', 'credit_card') NULL,
  UNIQUE KEY uq_tx_topup_request (student_id, topup_request_id),
  CONSTRAINT fk_tx_member FOREIGN KEY (student_id) REFERENCES members(student_id) ON DELETE SET NULL,
  CONSTRAINT fk_tx_card FOREIGN KEY (rfid_uid) REFERENCES cards(rfid_uid) ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS system_logs (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  session_id BIGINT NULL,
  level ENUM('info', 'warning', 'danger') NOT NULL DEFAULT 'info',
  source VARCHAR(32) NOT NULL,
  message VARCHAR(255) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_logs_session FOREIGN KEY (session_id) REFERENCES parking_sessions(id) ON DELETE SET NULL
) ENGINE=InnoDB;

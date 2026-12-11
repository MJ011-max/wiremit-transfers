-- Sample data (fake people, fake account numbers). Run after schema.sql.
-- Timestamps are relative to the moment this file is loaded, so the queries in
-- queries.sql always have something interesting to show.
-- Fees follow the rule: 3% of the amount, minimum USD 2.00; total = amount + fee.

INSERT INTO customers (full_name, email) VALUES
    ('Tendai Moyo',     'tendai.moyo@example.com'),
    ('Rudo Chikwanha',  'rudo.chikwanha@example.com'),
    ('Farai Ncube',     'farai.ncube@example.com'),
    ('Nyasha Dube',     'nyasha.dube@example.com');   -- never sends a transfer

INSERT INTO recipients (customer_id, full_name, bank_name, account_number, country, currency) VALUES
    (1, 'Chipo Moyo',       'CBZ Bank',   '0010000001', 'Zimbabwe', 'USD'),   -- recipient 1
    (1, 'Tafara Moyo',      'Stanbic',    '0010000002', 'Zimbabwe', 'ZWL'),   -- recipient 2
    (2, 'Blessing Sibanda', 'FBC Bank',   '0020000001', 'South Africa', 'ZAR'),   -- recipient 3
    (3, 'Kudzai Phiri',     'NMB Bank',   '0030000001', 'Zimbabwe', 'USD'),   -- recipient 4
    (4, 'Memory Zhou',      'Steward',    '0040000001', 'Zimbabwe', 'USD');   -- recipient 5

INSERT INTO transfers (customer_id, recipient_id, amount, fee, total, status, created_at) VALUES
    (1, 1,  100.00,  3.00,  103.00, 'PAID',      now() - interval '45 days'),
    (1, 1,  250.00,  7.50,  257.50, 'PAID',      now() - interval '20 days'),
    (1, 2,   50.00,  2.00,   52.00, 'PAID',      now() - interval '3 days'),
    (1, 2,  400.00, 12.00,  412.00, 'PENDING',   now() - interval '3 hours'),
    (1, 1,   20.00,  2.00,   22.00, 'CANCELLED', now() - interval '2 days'),
    (2, 3, 1000.00, 30.00, 1030.00, 'PAID',      now() - interval '6 days'),
    (2, 3,   66.67,  2.00,   68.67, 'PENDING',   now() - interval '2 days'),
    (2, 3,   10.00,  2.00,   12.00, 'FAILED',    now() - interval '10 hours'),
    (3, 4,  150.00,  4.50,  154.50, 'PAID',      now() - interval '1 day'),
    (3, 4,   75.00,  2.25,   77.25, 'PENDING',   now() - interval '20 minutes'),
    (3, 4,  500.00, 15.00,  515.00, 'PENDING',   now() - interval '40 days'),
    (3, 4,   30.00,  2.00,   32.00, 'FAILED',    now() - interval '5 days');

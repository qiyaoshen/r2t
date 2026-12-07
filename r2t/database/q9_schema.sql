CREATE TABLE nation (
    n_nationkey INT PRIMARY KEY, n_name CHAR(25) NOT NULL,
    n_regionkey INT NOT NULL, n_comment VARCHAR(152)
) ENGINE=InnoDB;
CREATE TABLE part (
    p_partkey INT PRIMARY KEY, p_name VARCHAR(55) NOT NULL,
    p_mfgr CHAR(25) NOT NULL, p_brand CHAR(10) NOT NULL, p_type VARCHAR(25) NOT NULL,
    p_size INT NOT NULL, p_container CHAR(10) NOT NULL,
    p_retailprice DECIMAL(15,2) NOT NULL, p_comment VARCHAR(23) NOT NULL
) ENGINE=InnoDB;
CREATE TABLE supplier (
    s_suppkey INT PRIMARY KEY, s_name CHAR(25) NOT NULL, s_address VARCHAR(40) NOT NULL,
    s_nationkey INT NOT NULL, s_phone CHAR(15) NOT NULL,
    s_acctbal DECIMAL(15,2) NOT NULL, s_comment VARCHAR(101) NOT NULL,
    FOREIGN KEY (s_nationkey) REFERENCES nation(n_nationkey)
) ENGINE=InnoDB;
CREATE TABLE partsupp (
    ps_partkey INT NOT NULL, ps_suppkey INT NOT NULL, ps_availqty INT NOT NULL,
    ps_supplycost DECIMAL(15,2) NOT NULL, ps_comment VARCHAR(199) NOT NULL,
    PRIMARY KEY(ps_partkey, ps_suppkey), FOREIGN KEY (ps_partkey) REFERENCES part(p_partkey),
    FOREIGN KEY (ps_suppkey) REFERENCES supplier(s_suppkey)
) ENGINE=InnoDB;

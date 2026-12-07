SELECT SUM(amount) AS total_profit
FROM (
    SELECT l.l_extendedprice * (1 - l.l_discount)
           - ps.ps_supplycost * l.l_quantity AS amount
    FROM lineitem AS l
    JOIN part AS p      ON p.p_partkey = l.l_partkey
    JOIN supplier AS s  ON s.s_suppkey = l.l_suppkey
    JOIN partsupp AS ps ON ps.ps_partkey = l.l_partkey
                       AND ps.ps_suppkey = l.l_suppkey
    JOIN orders AS o    ON o.o_orderkey = l.l_orderkey
    JOIN nation AS n    ON n.n_nationkey = s.s_nationkey
) AS profit

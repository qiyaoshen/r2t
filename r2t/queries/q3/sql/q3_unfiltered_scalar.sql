SELECT
    SUM(l.l_extendedprice * (1 - l.l_discount)) AS true_revenue
FROM customer AS c
JOIN orders AS o
    ON c.c_custkey = o.o_custkey
JOIN lineitem AS l
    ON o.o_orderkey = l.l_orderkey;

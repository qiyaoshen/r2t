SELECT COUNT(*) AS true_count
FROM customer AS c
JOIN orders AS o
    ON c.c_custkey = o.o_custkey
JOIN lineitem AS l
    ON o.o_orderkey = l.l_orderkey;

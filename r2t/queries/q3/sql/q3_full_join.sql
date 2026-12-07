SELECT
    c.c_custkey AS private_entity_id,
    l.l_orderkey,
    l.l_linenumber,
    l.l_extendedprice * (1 - l.l_discount) AS contribution
FROM customer AS c
JOIN orders AS o
    ON c.c_custkey = o.o_custkey
JOIN lineitem AS l
    ON o.o_orderkey = l.l_orderkey
WHERE c.c_mktsegment = 'BUILDING'
  AND o.o_orderdate < '1995-03-15'
  AND l.l_shipdate > '1995-03-15';

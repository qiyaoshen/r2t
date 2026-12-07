SELECT
    o.o_custkey AS private_entity_id,
    l.l_orderkey,
    l.l_linenumber,
    l.l_extendedprice * (1 - l.l_discount) AS revenue,
    ps.ps_supplycost * l.l_quantity AS cost
FROM lineitem AS l
JOIN part AS p      ON p.p_partkey = l.l_partkey
JOIN supplier AS s  ON s.s_suppkey = l.l_suppkey
-- 供货成本由零件和供应商共同决定。
JOIN partsupp AS ps ON ps.ps_partkey = l.l_partkey
                   AND ps.ps_suppkey = l.l_suppkey
JOIN orders AS o    ON o.o_orderkey = l.l_orderkey
JOIN nation AS n    ON n.n_nationkey = s.s_nationkey;

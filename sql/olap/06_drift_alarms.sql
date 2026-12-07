-- DRIFT ALARMS: weeks after the train period where any attribute's PSI crosses
-- the moderate-shift threshold (0.10).
SELECT week_num, split, attribute, round(psi::numeric, 3) AS psi, week_rows
FROM dw.mv_drift_psi
WHERE split <> 'train' AND psi >= 0.10
ORDER BY week_num, psi DESC;

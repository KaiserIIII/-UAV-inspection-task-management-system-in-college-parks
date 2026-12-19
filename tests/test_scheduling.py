"""Exercise scheduling SQL against an isolated, in-memory fixture."""
import sqlite3
import unittest
from datetime import datetime

from uav_inspection_gaussdb.scheduling import ScheduleError, create_task, change_status


class LocalCursor:
    """Translate driver placeholders. SQLite cannot exercise PostgreSQL row locks."""

    def __init__(self, db):
        self.cur = db.cursor()
        self.locks = []

    def execute(self, sql, params):
        if "FOR UPDATE" in sql:
            self.locks.append(sql.split("FROM ")[1].split()[0])
        args = tuple(str(p) if isinstance(p, datetime) else p for p in params)
        self.cur.execute(sql.replace("%s", "?").replace("FOR UPDATE", ""), args)

    def fetchone(self):
        return self.cur.fetchone()


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE drone(drone_id INTEGER PRIMARY KEY, status TEXT);
            CREATE TABLE battery(battery_id INTEGER PRIMARY KEY, status TEXT, power_level INT);
            CREATE TABLE pilot(pilot_id INTEGER PRIMARY KEY, status TEXT);
            CREATE TABLE inspection_area(area_id INTEGER PRIMARY KEY);
            CREATE TABLE inspection_task(
                task_id INTEGER PRIMARY KEY, area_id INT, drone_id INT, battery_id INT,
                pilot_id INT, plan_start_time TEXT, plan_end_time TEXT, task_status TEXT
            );
            INSERT INTO drone VALUES (1,'可用'),(2,'可用'),(3,'维修中');
            INSERT INTO battery VALUES (1,'可用',30),(2,'可用',80),(3,'可用',29),(4,'充电中',90);
            INSERT INTO pilot VALUES (1,'空闲'),(2,'空闲'),(3,'休假');
            INSERT INTO inspection_area VALUES (1);
        """)
        self.cur = LocalCursor(self.db)
        self.form = dict(area_id="1", drone_id="1", battery_id="1", pilot_id="1",
                         plan_start_time="2026-04-10T10:00", plan_end_time="2026-04-10T11:00")

    def add(self, **changes):
        create_task(self.cur, {**self.form, **changes})

    def statuses(self):
        return [r[0] for r in self.db.execute("SELECT task_status FROM inspection_task ORDER BY task_id")]

    def test_thirty_percent_allowed_and_lock_order_is_stable(self):
        self.add()
        self.assertEqual(self.cur.locks, ["drone", "battery", "pilot"])
        self.assertEqual(self.statuses(), ["未开始"])

    def test_each_busy_resource_rejects_partial_overlap(self):
        self.add()
        for key, label in [("battery_id", "电池"), ("drone_id", "无人机"), ("pilot_id", "飞手")]:
            with self.subTest(key=key), self.assertRaisesRegex(ScheduleError, label):
                other = dict(drone_id="2", battery_id="2", pilot_id="2")
                other[key] = "1"
                self.add(**other, plan_start_time="2026-04-10T09:30", plan_end_time="2026-04-10T10:01")
        self.assertEqual(self.statuses(), ["未开始"])

    def test_adjacent_intervals_and_independent_resources(self):
        self.add()
        self.add(plan_start_time="2026-04-10T11:00", plan_end_time="2026-04-10T12:00")
        self.add(plan_start_time="2026-04-10T09:00", plan_end_time="2026-04-10T10:00")
        self.add(drone_id="2", battery_id="2", pilot_id="2")
        self.assertEqual(len(self.statuses()), 4)

    def test_reactivation_checks_battery_and_excludes_self(self):
        self.add()
        change_status(self.cur, 1, "执行中")
        change_status(self.cur, 1, "已取消")
        self.add(drone_id="2", pilot_id="2")
        with self.assertRaisesRegex(ScheduleError, "电池"):
            change_status(self.cur, 1, "未开始")
        self.assertEqual(self.statuses(), ["已取消", "未开始"])
        change_status(self.cur, 2, "已完成")
        change_status(self.cur, 1, "执行中")
        self.assertEqual(self.statuses(), ["执行中", "已完成"])

    def test_reactivation_rechecks_charge(self):
        self.add()
        change_status(self.cur, 1, "已完成")
        self.db.execute("UPDATE battery SET power_level=10")
        with self.assertRaisesRegex(ScheduleError, "电池"):
            change_status(self.cur, 1, "未开始")
        self.assertEqual(self.statuses(), ["已完成"])

    def test_unavailable_missing_and_invalid_inputs(self):
        for key, value in [
            ("battery_id", "3"), ("battery_id", "4"), ("battery_id", "99"),
            ("drone_id", "3"), ("pilot_id", "3"), ("area_id", "9"),
            ("pilot_id", ""), ("drone_id", "-1"), ("area_id", "x"),
            ("plan_end_time", "2026-04-10T10:00"), ("plan_end_time", "2026-04-10T09:00"),
            ("plan_start_time", "2026-02-30T10:00"), ("plan_start_time", "2026-04-10"),
            ("plan_end_time", "2026-04-10T12:00+08:00"),
        ]:
            with self.subTest(key=key, value=value), self.assertRaises(ScheduleError):
                self.add(**{key: value})
        self.assertEqual(self.statuses(), [])

    def test_unknown_status_or_task(self):
        self.add()
        for task_id, status in [(1, "invalid"), (9, "已取消")]:
            with self.assertRaises(ScheduleError):
                change_status(self.cur, task_id, status)
        self.assertEqual(self.statuses(), ["未开始"])

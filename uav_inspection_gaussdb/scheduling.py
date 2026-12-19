"""Scheduling rules. The caller owns one READ COMMITTED transaction per write."""
from datetime import datetime


ACTIVE = ("未开始", "执行中")
STATUSES = ACTIVE + ("已完成", "已取消")


class ScheduleError(ValueError):
    """Validation failure suitable for displaying in the scheduling form."""


def _local_time(value):
    try:
        if len(value) < 16 or value[10] not in ("T", " "):
            raise ValueError
        timestamp = datetime.fromisoformat(value)
        if timestamp.tzinfo is not None:
            raise ValueError
        return timestamp
    except (ValueError, TypeError):
        raise ScheduleError("请填写有效的本地日期和时间") from None


def _one(cur, query, *params):
    cur.execute(query, params)
    return cur.fetchone()


def _check_resources(cur, task, *, check_availability=True):
    # All writers take the same locks in the same order, even when there are
    # no existing tasks to lock. Check overlaps in a subsequent statement.
    drone = _one(cur, "SELECT status FROM drone WHERE drone_id=%s FOR UPDATE", task["drone_id"])
    battery = _one(cur, "SELECT status, power_level FROM battery WHERE battery_id=%s FOR UPDATE",
                   task["battery_id"])
    pilot = _one(cur, "SELECT status FROM pilot WHERE pilot_id=%s FOR UPDATE", task["pilot_id"])
    if check_availability:
        if not drone or drone["status"] != "可用":
            raise ScheduleError("该无人机不可用")
        if not battery or battery["status"] != "可用" or battery["power_level"] < 30:
            raise ScheduleError("该电池不可用或电量低于 30%")
        if not pilot or pilot["status"] != "空闲":
            raise ScheduleError("该飞手不在空闲状态")

    overlap = """
        SELECT task_id, drone_id, battery_id, pilot_id FROM inspection_task
        WHERE task_status IN ('未开始', '执行中')
          AND (drone_id=%s OR battery_id=%s OR pilot_id=%s)
          AND plan_start_time < %s AND plan_end_time > %s
    """
    params = [task["drone_id"], task["battery_id"], task["pilot_id"],
              task["plan_end_time"], task["plan_start_time"]]
    if task["task_id"] is not None:
        overlap += " AND task_id <> %s"
        params.append(task["task_id"])
    conflict = _one(cur, overlap + " ORDER BY task_id LIMIT 1", *params)
    if conflict:
        names = [label for key, label in (("drone_id", "无人机"), ("battery_id", "电池"),
                                           ("pilot_id", "飞手")) if task[key] == conflict[key]]
        raise ScheduleError(f"{'、'.join(names)}时间冲突，已存在任务编号：{conflict['task_id']}")


def create_task(cur, form):
    try:
        task = {key: int(form[key]) for key in ("drone_id", "battery_id", "pilot_id", "area_id")}
        if not all(0 < value <= 2147483647 for value in task.values()):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise ScheduleError("请检查区域、无人机、电池和飞手编号") from None
    start = _local_time(form.get("plan_start_time", ""))
    end = _local_time(form.get("plan_end_time", ""))
    if end <= start:
        raise ScheduleError("结束时间必须晚于开始时间")
    if not _one(cur, "SELECT area_id FROM inspection_area WHERE area_id=%s", task["area_id"]):
        raise ScheduleError("巡检区域不存在")
    task.update(task_id=None, plan_start_time=start, plan_end_time=end)
    _check_resources(cur, task)
    cur.execute("""
        INSERT INTO inspection_task(area_id, drone_id, battery_id, pilot_id,
                                    plan_start_time, plan_end_time, task_status)
        VALUES(%s, %s, %s, %s, %s, %s, '未开始')
    """, (task["area_id"], task["drone_id"], task["battery_id"], task["pilot_id"], start, end))


def change_status(cur, task_id, status):
    if status not in STATUSES:
        raise ScheduleError("任务状态无效")
    task = _one(cur, "SELECT * FROM inspection_task WHERE task_id=%s FOR UPDATE", task_id)
    if not task:
        raise ScheduleError("任务不存在")
    if task["task_status"] == status:
        return
    if status in ACTIVE:
        _check_resources(cur, task, check_availability=task["task_status"] not in ACTIVE)
    cur.execute("UPDATE inspection_task SET task_status=%s WHERE task_id=%s", (status, task_id))

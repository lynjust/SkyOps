1：Plan-first 

实现 MissionSpec
生成 QGC .plan
校验 geofence / battery / altitude
QGC 手工打开复核

阶段 2：SITL Adapter

接 PX4 SITL / ArduPilot SITL
实现 list_connected_vehicles
实现 telemetry snapshot
实现 mission upload / start / pause
所有 L4 都走审批
阶段 3：真实飞控

加 command lease / active vehicle lock
加 ACK timeout
加 mission operation state machine
加 emergency abort policy
加 QGC 旁路监控
加飞控 profile：PX4 / ArduPilot 差异）
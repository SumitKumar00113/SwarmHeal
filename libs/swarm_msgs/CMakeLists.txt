cmake_minimum_required(VERSION 3.8)
project(swarm_msgs)

find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/Heartbeat.msg"
  "msg/Order.msg"
  "msg/Bid.msg"
  "msg/Claim.msg"
  "msg/Envelope.msg"
  "srv/Fault.srv"
)
ament_export_dependencies(rosidl_default_runtime)
ament_package()

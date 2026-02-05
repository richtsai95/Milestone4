import os
import stat

def get_user_input():
    print("=== Milestone 4: 流量控制自動化產生器 ===")
    config = {}

    # 輸入總頻寬
    while True:
        bw = input("1. 請輸入總頻寬上限 (例如 100mbit): ")
        if bw: 
            config['total_bw'] = bw
            break

    # 輸入流量數量
    while True:
        try:
            count = int(input("2. 請問要控制幾條流量 (數字): "))
            if count > 0: break
        except: pass

    flows = []
    print(f"\n--- 請依序輸入 {count} 條流量資訊 ---")
    for i in range(count):
        print(f"\n[流量 #{i+1}]")
        f = {}
        f['ip'] = input("  目標 IP (例如 192.168.40.200): ")
        f['port'] = input("  目標 Port (例如 12000): ")
        f['bw'] = input("  該流量頻寬 (例如 80mbit): ")
        f['dscp'] = input("  DSCP 值 (0-63, 例如 46): ")
        flows.append(f)

    config['flows'] = flows
    return config

def gen_script_a_router(config):
    filename = "script_a_control.sh"
    # 注意：請確認您的 UT 出口介面名稱，這裡是假設 enp0s9.100
    interface = "enp0s9.100" 

    with open(filename, "w") as f:
        f.write("#!/bin/bash\n")
        f.write("echo '>>> [Router] 開始套用 TC 與 DSCP 規則...'\n")
        # 清除舊規則
        f.write(f"sudo tc qdisc del dev {interface} root 2>/dev/null\n")
        f.write("sudo iptables -t mangle -F POSTROUTING\n")

        # 建立 HTB Root
        f.write(f"sudo tc qdisc add dev {interface} root handle 1: htb default 99\n")
        f.write(f"sudo tc class add dev {interface} parent 1: classid 1:1 htb rate {config['total_bw']} ceil {config['total_bw']}\n")

        # 迴圈建立規則
        for i, flow in enumerate(config['flows']):
            classid = 10 + i
            # 1. 建立子類別 (限速)
            f.write(f"echo '設定 Flow {i+1}: Port {flow['port']}, Bandwidth {flow['bw']}, DSCP {flow['dscp']}'\n")
            f.write(f"sudo tc class add dev {interface} parent 1:1 classid 1:{classid} htb rate {flow['bw']} ceil {flow['bw']} quantum 2000 burst 30k cburst 30k\n")

            # 2. 建立 Filter (導流)
            f.write(f"sudo tc filter add dev {interface} protocol ip parent 1: prio 1 flower dst_ip {flow['ip']} ip_proto tcp dst_port {flow['port']} flowid 1:{classid}\n")

            # 3. 設定 IPTables (標記 DSCP)
            f.write(f"sudo iptables -t mangle -A POSTROUTING -p tcp --dport {flow['port']} -d {flow['ip']} -j DSCP --set-dscp {flow['dscp']}\n")

        f.write("echo '>>> 規則套用完成！'\n")
        f.write(f"tc -s class show dev {interface}\n")

    os.chmod(filename, stat.S_IEXEC | stat.S_IRWXU)
    print(f"已生成 Router 用腳本: {filename}")

def gen_script_b_client(config):
    filename = "script_b_gen.sh"
    with open(filename, "w") as f:
        f.write("#!/bin/bash\n")
        f.write("echo '>>> [Client] 開始產生流量...'\n")

        for i, flow in enumerate(config['flows']):
            # 將 mbit 轉為 M 供 iperf 使用
            bw_val = flow['bw'].lower().replace('mbit', 'M')
            cmd = f"iperf3 -c {flow['ip']} -p {flow['port']} -b {bw_val} -t 20"
            f.write(f"echo '啟動 Iperf #{i+1} -> Port {flow['port']}'\n")
            # 背景執行 (&)
            f.write(f"{cmd} > iperf_flow_{i+1}.log 2>&1 &\n")

        f.write("wait\n")
        f.write("echo '>>> 所有測試結束，請檢查 log 檔'\n")
        f.write("grep 'receiver' iperf_flow_*.log\n")

    os.chmod(filename, stat.S_IEXEC | stat.S_IRWXU)
    print(f"已生成 Client 用腳本: {filename}")

if __name__ == "__main__":
    conf = get_user_input()
    gen_script_a_router(conf)
    gen_script_b_client(conf)

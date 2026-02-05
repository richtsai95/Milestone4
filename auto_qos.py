import os
import stat

def get_user_input():
    print("=== Milestone 4: 流量控制產生器 (802.1p CoS 版) ===")
    config = {}
    
    # 1. 總頻寬
    while True:
        bw = input("1. 請輸入總頻寬上限 (例如 100mbit): ")
        if bw: 
            config['total_bw'] = bw
            break
            
    # 2. 流量數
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
        
        # 【修改點】改問 CoS (0-7)
        while True:
            cos_in = input("  CoS 優先級 (0-7, 例如 5): ")
            if cos_in.isdigit() and 0 <= int(cos_in) <= 7:
                f['cos'] = cos_in
                break
            print("  輸入錯誤，請輸入 0 到 7 之間的數字。")
            
        flows.append(f)
    
    config['flows'] = flows
    return config

def gen_script_a_router(config):
    filename = "script_a_control.sh"
    # 請確保這是您的 VLAN 出口介面
    interface = "enp0s9.100" 
    
    with open(filename, "w") as f:
        f.write("#!/bin/bash\n")
        f.write("echo '>>> [Router] 開始套用 TC (802.1p CoS) 規則...'\n")
        
        # 1. 清除舊規則 (只清 TC，不需清 iptables)
        f.write(f"sudo tc qdisc del dev {interface} root 2>/dev/null\n")
        
        # 2. 建立 HTB Root
        f.write(f"sudo tc qdisc add dev {interface} root handle 1: htb default 99\n")
        f.write(f"sudo tc class add dev {interface} parent 1: classid 1:1 htb rate {config['total_bw']} ceil {config['total_bw']}\n")
        
        # 安全網 Class 99
        f.write(f"sudo tc class add dev {interface} parent 1:1 classid 1:99 htb rate {config['total_bw']} ceil {config['total_bw']} quantum 2000\n")

        # 3. 迴圈建立規則
        for i, flow in enumerate(config['flows']):
            classid = 10 + i
            f.write(f"\n# --- Flow #{i+1} (Port {flow['port']} -> CoS {flow['cos']}) ---\n")
            
            # (A) 建立限速類別 (Class)
            f.write(f"sudo tc class add dev {interface} parent 1:1 classid 1:{classid} htb rate {flow['bw']} ceil {flow['bw']} quantum 2000 burst 30k cburst 30k\n")
            
            # (B) 建立過濾器 (Filter) + 設定 CoS (skbedit)
            # 【關鍵修改】加入 action skbedit priority {cos}
            f.write(f"sudo tc filter add dev {interface} protocol ip parent 1: prio 1 flower dst_ip {flow['ip']} ip_proto tcp dst_port {flow['port']} action skbedit priority {flow['cos']} flowid 1:{classid}\n")
            
        f.write("\necho '>>> 規則套用完成！'\n")
        f.write(f"tc -s class show dev {interface}\n")
    
    os.chmod(filename, stat.S_IEXEC | stat.S_IRWXU)
    print(f"已生成 Router 用腳本: {filename}")

def gen_script_b_client(config):
    filename = "script_b_gen.sh"
    with open(filename, "w") as f:
        f.write("#!/bin/bash\n")
        f.write("echo '>>> [Client] 開始產生流量...'\n")
        
        for i, flow in enumerate(config['flows']):
            bw_val = flow['bw'].lower().replace('mbit', 'M')
            cmd = f"iperf3 -c {flow['ip']} -p {flow['port']} -b {bw_val} -t 30"
            f.write(f"echo '啟動 Iperf #{i+1} -> Port {flow['port']}'\n")
            f.write(f"{cmd} > iperf_flow_{i+1}.log 2>&1 &\n")
        
        f.write("wait\n")
        f.write("echo '>>> 測試結束，檢查 log...'\n")
        f.write("grep 'receiver' iperf_flow_*.log\n")

    os.chmod(filename, stat.S_IEXEC | stat.S_IRWXU)
    print(f"已生成 Client 用腳本: {filename}")

if __name__ == "__main__":
    conf = get_user_input()
    gen_script_a_router(conf)
    gen_script_b_client(conf)

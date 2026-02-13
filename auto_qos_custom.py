import os
import stat

def get_role_config():
    print("\n=== 雙向 QoS 設定 (嚴格限速版) ===")
    print("請問這台機器是？")
    print("  1. UT (Bridge - 負責 AppC->AppS 上傳限速)")
    print("  2. FT (Router - 負責 AppS->AppC 下載限速)")
    role_choice = input("請選擇 (1/2): ")
    
    config = {}
    if role_choice == '1': # UT 模式
        config['role'] = "UT"
        # UT 規則下在接往 SAT 的實體網卡 (請依實際情況修改)
        config['iface'] = "enp0s9" 
        config['target_ip'] = "192.168.40.200" # 目標 AppS
        print(f"\n[UT 模式] 將在 {config['iface']} 上套用 VLAN Pop/Push 規則")
    else: # FT 模式
        config['role'] = "FT"
        # FT 規則下在接往 AppC 的 VLAN 介面
        config['iface'] = "enp0s8.100"
        config['target_ip'] = "192.168.10.20"  # 目標 AppC
        print(f"\n[FT 模式] 將在 {config['iface']} 上套用標準規則")

    user_iface = input(f"確認介面名稱 (Enter 使用預設值 {config['iface']}): ")
    if user_iface: config['iface'] = user_iface
    
    config['total_bw'] = input("總頻寬 (例如 60mbit): ")
    if "mbit" not in config['total_bw']: config['total_bw'] += "mbit"
    
    return config

def get_flows(config):
    flows = []
    print("\n--- 設定流量規則 ---")
    try:
        count = int(input("要設定幾條流量? "))
    except:
        count = 1
        
    for i in range(count):
        print(f"\n[流量 #{i+1}]")
        f = {}
        f['port'] = input("  目標 Port (例如 12000): ")
        
        # 關鍵：設定嚴格頻寬
        f['bw'] = input(f"  嚴格限制頻寬 (例如 15mbit): ")
        if "mbit" not in f['bw']: f['bw'] += "mbit"
        
        f['cos'] = input("  CoS 優先權 (0-7): ")
        flows.append(f)
    return flows

def generate_script(config, flows):
    filename = "run_qos_strict.sh"
    with open(filename, "w") as f:
        f.write("#!/bin/bash\n")
        f.write(f"echo '>>> 設定 {config['role']} 嚴格 QoS 規則 (目標: {config['target_ip']})...'\n")
        
        # 1. 清除舊規則
        f.write(f"sudo tc qdisc del dev {config['iface']} root 2>/dev/null\n")
        
        # 2. 建立 Root
        f.write(f"sudo tc qdisc add dev {config['iface']} root handle 1: htb default 99\n")
        f.write(f"sudo tc class add dev {config['iface']} parent 1: classid 1:1 htb rate {config['total_bw']} ceil {config['total_bw']}\n")
        f.write(f"sudo tc class add dev {config['iface']} parent 1:1 classid 1:99 htb rate 1mbit ceil {config['total_bw']} prio 7\n")

        for i, flow in enumerate(flows):
            cid = 10 + i
            prio = 0 if int(flow['cos']) >= 5 else 1
            
            f.write(f"\n# --- Flow #{i+1} Port {flow['port']} Strict Limit {flow['bw']} ---\n")
            
            # 【關鍵】: rate = ceil (不借用頻寬，嚴格執行)
            f.write(f"sudo tc class add dev {config['iface']} parent 1:1 classid 1:{cid} htb rate {flow['bw']} ceil {flow['bw']} prio {prio}\n")
            
            # 設定過濾器
            if config['role'] == "UT":
                # UT 專用：VLAN Pop/Push (解決 Bridge 標籤問題)
                cmd = (f"sudo tc filter add dev {config['iface']} parent 1: prio 1 "
                       f"protocol 802.1q flower vlan_id 100 vlan_ethtype ipv4 "
                       f"dst_ip {config['target_ip']} ip_proto tcp dst_port {flow['port']} "
                       f"action vlan pop pipe "
                       f"action vlan push id 100 priority {flow['cos']} pipe "
                       f"action skbedit priority {flow['cos']} "
                       f"flowid 1:{cid}")
                f.write(cmd + "\n")
            else:
                # FT 專用：標準路由模式
                cmd = (f"sudo tc filter add dev {config['iface']} parent 1: prio 1 "
                       f"protocol ip flower dst_ip {config['target_ip']} ip_proto tcp dst_port {flow['port']} "
                       f"action skbedit priority {flow['cos']} "
                       f"flowid 1:{cid}")
                f.write(cmd + "\n")

        f.write(f"\n# 顯示結果\n")
        f.write(f"tc -s class show dev {config['iface']}\n")
        f.write("echo '✅ QoS 設定完成！'\n")
    
    os.chmod(filename, stat.S_IEXEC | stat.S_IRWXU)
    print(f"\n腳本已生成: {filename}")
    print(f"請執行 ./{filename} 來套用")

if __name__ == "__main__":
    conf = get_role_config()
    flows = get_flows(conf)
    generate_script(conf, flows)
